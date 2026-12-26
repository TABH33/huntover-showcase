from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from app.adapters.mail_sender import OutgoingMail, SentMail
from app.core.errors import HuntOverError
from app.core.names import display_name
from app.db.models import current_time
from app.modules.digest import DigestService
from app.modules.emailing import EmailApplicationService, OutboundStatus
from app.modules.profile import ProfileService
from app.modules.reports.format import build_report_mail, compose_report
from app.modules.reports.schemas import ReportFacts
from app.modules.rescore import RescoreSummary

PROVIDER = "gmail"
FAILURE_WINDOW = timedelta(days=1)


class ReportMailer(Protocol):
    def can_send(self, provider: str) -> bool: ...

    def send_message(self, provider: str, mail: OutgoingMail) -> SentMail: ...


class RescoreReporter(Protocol):
    def summarize_unreported(self) -> RescoreSummary | None: ...

    def mark_reported(self, run_id: int) -> None: ...


class NoRescoreReport:
    def summarize_unreported(self) -> RescoreSummary | None:
        return None

    def mark_reported(self, run_id: int) -> None:
        """Nothing was summarised, so there is nothing to mark."""


@dataclass(frozen=True)
class ReportSources:
    digest: DigestService
    emails: EmailApplicationService
    profiles: ProfileService
    mailer: ReportMailer
    rescore: RescoreReporter = field(default_factory=NoRescoreReport)


@dataclass(frozen=True)
class ReportRules:
    dashboard_url: str
    timezone: str
    clock: Callable[[], datetime] = current_time


class DailyReportService:
    """Mails the owner a short summary. It is not an application: it skips the send window, the
    holiday rules and the daily email cap, and it is never written to the outbox or tracker."""

    def __init__(self, sources: ReportSources, rules: ReportRules) -> None:
        self._sources = sources
        self._rules = rules

    def send(self, failures: list[str]) -> str:
        if not self._sources.mailer.can_send(PROVIDER):
            raise HuntOverError("The daily report was not sent: Gmail is not connected to send.")
        profile = self._sources.profiles.get_profile()
        facts = ReportFacts(
            digest=self._sources.digest.build(),
            emails_waiting=self._sources.emails.summarize().pending_approval,
            failures=[*failures, *self._failed_emails()],
            rescore=self._sources.rescore.summarize_unreported(),
        )
        today = self._rules.clock().astimezone(ZoneInfo(self._rules.timezone)).date()
        content = compose_report(facts, today, self._rules.dashboard_url)
        mail = build_report_mail(profile.email, content, display_name(profile.full_name))
        sent = self._sources.mailer.send_message(PROVIDER, mail)
        if facts.rescore is not None:
            self._sources.rescore.mark_reported(facts.rescore.run_id)
        return sent.message_id

    def _failed_emails(self) -> list[str]:
        since = self._rules.clock() - FAILURE_WINDOW
        return [
            f"Email to {item.company} failed: {item.error}"
            for item in self._sources.emails.list_outbox()
            if item.status == OutboundStatus.FAILED and item.created_at >= since
        ]
