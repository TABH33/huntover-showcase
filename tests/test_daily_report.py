from datetime import UTC, date, datetime

import pytest
from sqlmodel import Session

from app.api.digest_dependencies import provide_digest_service
from app.api.resolve import resolve_dependency
from app.core.errors import HuntOverError
from app.db.models import ProfileData
from app.db.users import ensure_user
from app.modules.digest import Digest, DigestService
from app.modules.digest.schemas import DailyTarget, UsageDigest, WaitingDigest
from app.modules.emailing import OutboundStatus
from app.modules.inbox import JobRecord
from app.modules.reports import DailyReportService, ReportRules, ReportSources
from app.modules.reports.format import compose_report
from app.modules.reports.schemas import ReportFacts
from app.modules.tracker import ReplyEvent
from fakes import FakeSendingPort

NOW = datetime(2026, 12, 25, 9, 0, tzinfo=UTC)
DASHBOARD = "http://localhost:5173"


def make_job(number: int, score: int) -> JobRecord:
    return JobRecord(
        id=number,
        title=f"Junior Developer {number}",
        company=f"Example Studio {number}",
        url="https://example.com",
        source="test",
        description="",
        fit_score=score,
    )


def make_digest(**changes) -> Digest:
    digest = Digest(
        generated_at=NOW,
        new_top_jobs=[make_job(n, 90 - n) for n in range(1, 6)],
        top_jobs=[],
        waiting=WaitingDigest(total=20, by_kind={"ready_to_apply": 7, "quick_apply": 9}),
        replies=[
            ReplyEvent(
                application_id=1,
                title="Graduate Engineer",
                company="Acme",
                status="assessment",
                note="Online test",
                received_at=NOW,
                due_on=date(2026, 12, 30),
            )
        ],
        usage=UsageDigest(
            calls_today=3,
            call_cap=20,
            tokens_today=16_601,
            token_cap=200_000,
            month_cost_aud=3.7,
            month_budget_aud=10.0,
            paused_until=None,
        ),
        daily_target=DailyTarget(target=15, applied_today=4, min_fit_score=70, eligible_jobs=12),
    )
    return digest.model_copy(update=changes)


def test_the_subject_names_the_app_and_the_date() -> None:
    subject, _ = compose_report(ReportFacts(make_digest(), 0), date(2026, 12, 25), DASHBOARD)

    assert subject == "Hunt\u00d8ver daily report \u2013 25 Dec 2026"


def test_the_body_has_every_section_and_only_the_top_three_jobs() -> None:
    facts = ReportFacts(make_digest(), emails_waiting=2, failures=["Board X was unreachable"])

    _, body = compose_report(facts, date(2026, 12, 25), DASHBOARD)

    assert "Applications today: 4 of 15" in body
    assert "Ready to apply: 7" in body and "Quick apply: 9" in body
    assert "Emails waiting for your approval: 2" in body
    assert "89  Junior Developer 1" in body and "87  Junior Developer 3" in body
    assert "Junior Developer 4" not in body
    assert "assessment - Graduate Engineer, Acme (due 30 Dec): Online test" in body
    assert "3 of 20 calls, 16,601 of 200,000 tokens" in body
    assert "  - Board X was unreachable" in body
    assert body.endswith(f"Dashboard: {DASHBOARD}")


def test_a_quiet_day_says_so() -> None:
    quiet = make_digest(new_top_jobs=[], replies=[])

    _, body = compose_report(ReportFacts(quiet, 0), date(2026, 12, 25), DASHBOARD)

    assert "New matches: none" in body
    assert "none since yesterday" in body
    assert "Problems: nothing failed." in body


class StubDigest:
    def build(self) -> Digest:
        return make_digest()


class StubEmails:
    def __init__(self, failed: list) -> None:
        self._failed = failed

    def summarize(self):
        return type("Summary", (), {"pending_approval": 3})()

    def list_outbox(self) -> list:
        return self._failed


class StubProfiles:
    def get_profile(self) -> ProfileData:
        return ProfileData(full_name="Ada Augusta Lovelace", email="ada@example.com")


def build_service(mail: FakeSendingPort, failed: list | None = None) -> DailyReportService:
    sources = ReportSources(StubDigest(), StubEmails(failed or []), StubProfiles(), mail)
    return DailyReportService(sources, ReportRules(DASHBOARD, "Australia/Sydney", lambda: NOW))


def test_the_report_goes_to_the_profile_address_under_the_profile_name() -> None:
    mail = FakeSendingPort()

    build_service(mail).send(["The pipeline stopped early"])

    provider, sent = mail.sent[0]
    assert (provider, sent.to_address, sent.from_name) == (
        "gmail",
        "ada@example.com",
        "Ada Lovelace",
    )
    assert sent.subject == "Hunt\u00d8ver daily report \u2013 25 Dec 2026"
    assert "Emails waiting for your approval: 3" in sent.body
    assert "The pipeline stopped early" in sent.body
    assert sent.attachments == ()


def test_failed_emails_from_the_last_day_are_listed() -> None:
    failed = type(
        "Item",
        (),
        {
            "status": OutboundStatus.FAILED,
            "company": "Acme",
            "error": "Gmail said no",
            "created_at": NOW,
        },
    )()
    mail = FakeSendingPort()

    build_service(mail, [failed]).send([])

    assert "Email to Acme failed: Gmail said no" in mail.sent[0][1].body


def test_nothing_is_sent_when_gmail_cannot_send() -> None:
    mail = FakeSendingPort(allowed=False)

    with pytest.raises(HuntOverError, match="not connected"):
        build_service(mail).send([])

    assert mail.sent == []


def test_a_background_job_can_build_the_digest_without_a_request(session: Session) -> None:
    ensure_user(session, 1)

    service = resolve_dependency(provide_digest_service, session, 1)

    assert isinstance(service, DigestService)
    assert service.build().daily_target.applied_today == 0
