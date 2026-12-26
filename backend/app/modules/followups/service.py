from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.adapters.follow_up_writing import FollowUpRequest, FollowUpWriter
from app.core.descriptions import describe_profile
from app.core.errors import AiReplyError, AiUnavailableError, FollowUpNotFoundError
from app.core.job_text import short_title
from app.db.models import ApplicationStatus, FollowUpStatus, current_time
from app.modules.emailing import is_no_reply, is_system_address
from app.modules.followups.repository import FollowUpRepository
from app.modules.followups.schemas import (
    FollowUp,
    FollowUpReport,
    NewFollowUp,
    StoredFollowUp,
)
from app.modules.profile import ProfileService
from app.modules.tracker import TrackedApplication, TrackerService

AWAITING_REPLY = (ApplicationStatus.APPLIED, ApplicationStatus.WAITING)


def has_exchange(application: TrackedApplication) -> bool:
    """Either side wrote after the application, so a chase would be rude."""
    exchanged = application.last_exchange_at
    return exchanged is not None and (
        application.applied_at is None or exchanged >= application.applied_at
    )


def has_human_contact(application: TrackedApplication) -> bool:
    address = application.contact_email.strip()
    return bool(address) and not is_no_reply(address) and not is_system_address(address)


@dataclass(frozen=True)
class FollowUpRules:
    after_days: int
    batch_limit: int


@dataclass(frozen=True)
class FollowUpTools:
    repository: FollowUpRepository
    writer: FollowUpWriter
    profiles: ProfileService
    clock: Callable[[], datetime] = current_time


class FollowUpService:
    """Drafts a polite chase for applications without a reply. It never sends anything."""

    def __init__(self, tracker: TrackerService, tools: FollowUpTools, rules: FollowUpRules) -> None:
        self._tracker = tracker
        self._tools = tools
        self._rules = rules

    def find_due(self) -> list[TrackedApplication]:
        cutoff = self._tools.clock() - timedelta(days=self._rules.after_days)
        already = self._tools.repository.application_ids()
        waiting = [
            application
            for status in AWAITING_REPLY
            for application in self._tracker.list_applications(status)
        ]
        return [
            application
            for application in waiting
            if application.id not in already
            and has_human_contact(application)
            and application.employer_activity_at is None
            and not has_exchange(application)
            and application.applied_at is not None
            and application.applied_at <= cutoff
        ]

    def draft_due(self) -> FollowUpReport:
        report = FollowUpReport()
        for application in self.find_due()[: self._rules.batch_limit]:
            try:
                self._draft_for(application)
            except (AiReplyError, AiUnavailableError) as error:
                report.failed += 1
                report.problems.append(f"{application.company}: {error}")
            else:
                report.drafted += 1
        return report

    def list_drafts(self) -> list[FollowUp]:
        stored = self._tools.repository.list_with_status(FollowUpStatus.DRAFT)
        return [self._describe(item) for item in stored]

    def edit_text(self, follow_up_id: int, text: str) -> FollowUp:
        self._find(follow_up_id)
        self._tools.repository.update_text(follow_up_id, text)
        return self._describe(self._find(follow_up_id))

    def mark_sent(self, follow_up_id: int) -> None:
        self._close(follow_up_id, FollowUpStatus.SENT)

    def dismiss(self, follow_up_id: int) -> None:
        self._close(follow_up_id, FollowUpStatus.DISMISSED)

    def _draft_for(self, application: TrackedApplication) -> None:
        profile = self._tools.profiles.get_profile()
        request = FollowUpRequest(
            title=short_title(application.title),
            company=application.company,
            applied_on=application.applied_at.date(),
            candidate_facts=describe_profile(profile),
        )
        drafted = self._tools.writer.write(request)
        self._tools.repository.add(
            NewFollowUp(
                application_id=application.id,
                subject=f"Following up on my application: {request.title}",
                text=f"Hello,\n\n{drafted.body}\n\nKind regards,\n{profile.full_name}",
                provider=drafted.provider,
                flags=drafted.flags,
            )
        )

    def _close(self, follow_up_id: int, status: FollowUpStatus) -> None:
        self._find(follow_up_id)
        self._tools.repository.update_status(follow_up_id, status)

    def _find(self, follow_up_id: int) -> StoredFollowUp:
        found = self._tools.repository.find(follow_up_id)
        if found is None:
            raise FollowUpNotFoundError(follow_up_id)
        return found

    def _describe(self, stored: StoredFollowUp) -> FollowUp:
        application = self._tracker.get_application(stored.application_id)
        applied_at = application.applied_at
        return FollowUp(
            **stored.model_dump(),
            title=application.title,
            company=application.company,
            contact_email=application.contact_email,
            applied_on=applied_at.date() if applied_at else None,
        )
