import itertools
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.adapters.mail_sender import Attachment, OutgoingMail, build_mime, encode_for_gmail
from app.adapters.pdf_documents import FpdfRenderer
from app.core.errors import MailAccessError
from app.db.models import ApplicationStatus, ProfileData
from app.modules.applied import AppliedJobsService, AppliedRules
from app.modules.documents import DocumentService, DocumentTools
from app.modules.emailing import (
    EmailApplicationService,
    EmailConfig,
    EmailKind,
    EmailParties,
    EmailRules,
    EmailTools,
    OutboundStatus,
)
from app.modules.emailing.rules import is_in_window, next_send_time, recipient_problem
from app.modules.inbox import FitDetails, InboxService, JobRecord, JobResolution, NewJob
from app.modules.profile import ProfileService
from app.modules.tracker import TrackerService
from fakes import (
    FakeApplicationEmailWriter,
    FakeCompanyBriefing,
    FakeCoverLetterFile,
    FakeCvStore,
    FakeFollowUpWriter,
    FakeFullAdSource,
    FakeLetterWriter,
    FakePdfRenderer,
    FakeSendingPort,
    InMemoryApplicationRepository,
    InMemoryJobRepository,
    InMemoryLetterRepository,
    InMemoryOutboxRepository,
    InMemoryProfileRepository,
)

ZONE_OFFSET = timedelta(hours=11)  # Sydney in December
RULES = EmailRules(
    enabled=True,
    daily_cap=10,
    company_cooldown_days=30,
    spacing_minutes=(10, 30),
    window_hours=(9, 17),
    timezone="Australia/Sydney",
    preview_days=7,
    autopilot_min_fit_score=70,
)
# Monday 15 Dec 2026, 10:00 in Sydney
MONDAY_MORNING = datetime(2026, 12, 14, 23, 0, tzinfo=UTC)
LONG_AD = "Build reliable software with a friendly team. " * 20


class Clock:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment


class Rig:
    def __init__(
        self,
        flags: list[str] | None = None,
        rules: EmailRules = RULES,
        cv_file: str = "1/original.pdf",
    ) -> None:
        self._numbers = itertools.count(1)
        self.clock = Clock(MONDAY_MORNING)
        self.jobs = InboxService(InMemoryJobRepository())
        self.tracker = TrackerService(InMemoryApplicationRepository())
        self.outbox = InMemoryOutboxRepository(self.clock)
        self.mail = FakeSendingPort()
        profiles = ProfileService(InMemoryProfileRepository())
        profiles.save_profile(
            ProfileData(
                full_name="Ada Lovelace Example",
                email="ada@example.com",
                phone="0400 000 000",
                cv_file=cv_file,
                target_roles=["Graduate Software Engineer", "Junior AI Engineer"],
            )
        )
        documents = DocumentService(
            profiles,
            self.jobs,
            DocumentTools(
                writer=FakeLetterWriter(),
                files=FakeCoverLetterFile(Path(".")),
                letters=InMemoryLetterRepository(),
                briefing=FakeCompanyBriefing(),
                ads=FakeFullAdSource(LONG_AD),
            ),
        )
        applied = AppliedJobsService(self.tracker, AppliedRules(30))
        parties = EmailParties(self.outbox, self.jobs, self.tracker, applied)
        self.writer = FakeApplicationEmailWriter(flags)
        self.follow_up_writer = FakeFollowUpWriter()
        tools = EmailTools(
            profiles, self.writer, documents, self.mail, FakeCvStore(), self.follow_up_writer
        )
        config = EmailConfig(rules, now=self.clock, rng=random.Random(1), pdf=FakePdfRenderer())
        self.service = EmailApplicationService(parties, tools, config)

    def job(
        self, company: str = "Acme", email: str = "careers@acme.example", score: int = 80, **fields
    ) -> JobRecord:
        created = self.jobs.add_job(
            NewJob(
                title=f"Junior Developer {next(self._numbers)}",
                company=company,
                description=LONG_AD,
            )
        )
        self.jobs.record_fit(created.id, FitDetails(score=score, reasons=[], missing_skills=[]))
        resolution = JobResolution(
            status="apply_email",
            apply_email=email,
            apply_email_source="https://acme.example/careers",
            **fields,
        )
        self.jobs.record_resolution(created.id, resolution)
        return self.jobs.get_job(created.id)

    def after_preview(self) -> None:
        self.service.prepare(self.job("Warmup Co", "jobs@warmup.example"))
        self.clock.moment += timedelta(days=8)
        # move to the following Monday morning
        while (self.clock.moment + ZONE_OFFSET).weekday() != 0:
            self.clock.moment += timedelta(days=1)


def test_recipient_rules_refuse_missing_portal_no_reply_and_bounced_addresses() -> None:
    rig = Rig()
    assert "no published" in recipient_problem(rig.job(email=""), set())
    assert "portal" in recipient_problem(rig.job(portal_only=True), set())
    assert "no-reply" in recipient_problem(rig.job(email="no-reply@acme.example"), set())
    assert "bounced" in recipient_problem(rig.job(email="old@acme.example"), {"old@acme.example"})
    assert recipient_problem(rig.job(), set()) == ""


def test_sends_only_inside_the_weekday_window_in_sydney() -> None:
    saturday = datetime(2026, 12, 19, 1, 0, tzinfo=UTC)
    monday_evening = datetime(2026, 12, 15, 7, 0, tzinfo=UTC)

    assert is_in_window(MONDAY_MORNING, RULES)
    assert not is_in_window(saturday, RULES)
    assert not is_in_window(monday_evening, RULES)


def test_the_next_slot_is_10_to_30_minutes_later_and_inside_the_window() -> None:
    slot = next_send_time(MONDAY_MORNING, RULES, random.Random(3))

    assert timedelta(minutes=10) <= slot - MONDAY_MORNING <= timedelta(minutes=30)
    assert is_in_window(slot, RULES)


def test_a_slot_after_hours_moves_to_the_next_weekday_morning() -> None:
    friday_evening = datetime(2026, 12, 18, 6, 50, tzinfo=UTC)  # 17:50 Sydney

    slot = next_send_time(friday_evening, RULES, random.Random(3))
    local = slot + ZONE_OFFSET

    assert is_in_window(slot, RULES)
    assert local.weekday() == 0 and local.hour == 9


def test_the_first_week_every_email_waits_for_approval() -> None:
    rig = Rig()

    outcome = rig.service.prepare(rig.job())

    assert rig.outbox.records[outcome.outbound_id].status == OutboundStatus.PENDING_APPROVAL
    subject = rig.outbox.records[outcome.outbound_id].subject
    assert subject.startswith("Application: Junior Developer")
    assert subject.endswith("\u2013 Ada Lovelace Example")


def test_after_the_preview_a_confident_unflagged_email_is_queued_and_spaced() -> None:
    rig = Rig()
    rig.after_preview()

    outcome = rig.service.prepare(rig.job("Beta Co", "jobs@beta.example", score=85))

    record = rig.outbox.records[outcome.outbound_id]
    assert record.status == OutboundStatus.QUEUED
    assert is_in_window(record.scheduled_for, RULES)


def test_a_flagged_email_still_needs_approval_after_the_preview() -> None:
    rig = Rig(flags=["claims 10 years of Go"])
    rig.after_preview()

    outcome = rig.service.prepare(rig.job("Beta Co", "jobs@beta.example", score=90))

    assert rig.outbox.records[outcome.outbound_id].status == OutboundStatus.PENDING_APPROVAL


def test_a_fit_below_the_autopilot_score_needs_approval() -> None:
    rig = Rig()
    rig.after_preview()

    outcome = rig.service.prepare(rig.job("Beta Co", "jobs@beta.example", score=65))

    assert rig.outbox.records[outcome.outbound_id].status == OutboundStatus.PENDING_APPROVAL


def test_the_same_company_is_not_emailed_twice_within_30_days() -> None:
    rig = Rig()
    rig.service.prepare(rig.job("Beta Co", "jobs@beta.example"))

    second = rig.service.prepare(rig.job("Beta Co", "careers@beta.example"))

    assert "30 days" in second.skipped_because


def test_the_same_job_is_not_prepared_twice() -> None:
    rig = Rig()
    job = rig.job()
    rig.service.prepare(job)

    assert "already exists" in rig.service.prepare(job).skipped_because


def test_the_daily_cap_pushes_further_emails_to_the_next_day() -> None:
    rig = Rig()
    rig.after_preview()
    records = [
        rig.outbox.records[
            rig.service.prepare(rig.job(f"Co {n}", f"jobs@co{n}.example")).outbound_id
        ]
        for n in range(11)
    ]

    days = [(record.scheduled_for + ZONE_OFFSET).date() for record in records]

    assert days.count(days[0]) <= 10
    assert days[-1] > days[0]


def test_approving_queues_the_email_and_writes_the_audit_log() -> None:
    rig = Rig()
    outcome = rig.service.prepare(rig.job())

    queued = rig.service.approve(outcome.outbound_id)

    assert queued.status == OutboundStatus.QUEUED
    assert [entry.event for entry in rig.outbox.list_audit(queued.id)] == [
        "drafted",
        "held",
        "approved",
        "queued",
    ]


def test_an_edited_body_is_what_gets_sent() -> None:
    rig = Rig()
    outcome = rig.service.prepare(rig.job())
    rig.service.edit(outcome.outbound_id, "A better note.")
    rig.service.approve(outcome.outbound_id)
    rig.clock.moment += timedelta(hours=2)

    rig.service.dispatch_due()

    assert "A better note." in rig.mail.sent[0][1].body


def test_without_a_stored_original_cv_no_email_is_prepared() -> None:
    rig = Rig(cv_file="")

    outcome = rig.service.prepare(rig.job())

    assert "original CV" in outcome.skipped_because


def test_a_due_email_is_sent_with_two_pdf_attachments_and_creates_the_application() -> None:
    rig = Rig()
    job = rig.job()
    outcome = rig.service.prepare(job)
    rig.service.approve(outcome.outbound_id)
    rig.clock.moment += timedelta(hours=2)

    sent = rig.service.dispatch_due()

    mail = rig.mail.sent[0][1]
    application = rig.tracker.list_applications(None)[0]
    assert sent.status == OutboundStatus.SENT
    assert mail.to_address == "careers@acme.example"
    assert [a.file_name for a in mail.attachments] == [
        "Ada_Lovelace_Example_CV.pdf",
        "Ada_Lovelace_Example_Cover_Letter_Acme.pdf",
    ]
    assert mail.attachments[0].content == b"%PDF-original CV bytes"
    assert mail.attachments[1].content.startswith(b"%PDF")
    assert (application.status, application.job_id) == (ApplicationStatus.APPLIED, job.id)
    assert application.follow_up_on is not None


def test_nothing_is_sent_before_its_slot_or_outside_the_window() -> None:
    rig = Rig()
    rig.service.approve(rig.service.prepare(rig.job()).outbound_id)

    assert rig.service.dispatch_due() is None
    rig.clock.moment = datetime(2026, 12, 19, 1, 0, tzinfo=UTC)  # Saturday
    assert rig.service.dispatch_due() is None
    assert rig.mail.sent == []


def test_nothing_is_sent_when_sending_is_disabled_or_not_permitted() -> None:
    rig = Rig()
    rig.service.approve(rig.service.prepare(rig.job()).outbound_id)
    rig.clock.moment += timedelta(hours=2)
    rig.mail.allowed = False

    assert rig.service.dispatch_due() is None


def test_a_failed_send_is_recorded_and_not_retried_blindly() -> None:
    rig = Rig()
    outcome = rig.service.prepare(rig.job())
    rig.service.approve(outcome.outbound_id)
    rig.clock.moment += timedelta(hours=2)
    rig.mail.failure = MailAccessError("Gmail said no")

    failed = rig.service.dispatch_due()

    assert failed.status == OutboundStatus.FAILED
    assert "Gmail said no" in failed.error
    assert rig.tracker.list_applications(None) == []


def test_a_bounce_marks_the_address_bad_and_blocks_it() -> None:
    rig = Rig()
    outcome = rig.service.prepare(rig.job())
    rig.service.approve(outcome.outbound_id)
    rig.clock.moment += timedelta(hours=2)
    rig.service.dispatch_due()

    marked = rig.service.mark_bounced("careers@acme.example", "550 no such user")

    assert marked == 1
    assert rig.outbox.records[outcome.outbound_id].status == OutboundStatus.BOUNCED
    later = rig.service.prepare(rig.job("Other Co", "careers@acme.example"))
    assert "bounced" in later.skipped_because


def test_the_summary_reports_the_queue_and_the_preview_state() -> None:
    rig = Rig()
    rig.service.prepare(rig.job())

    summary = rig.service.summarize()

    assert (summary.pending_approval, summary.queued, summary.sent) == (1, 0, 0)
    assert summary.preview and summary.can_send


def test_the_mime_message_carries_the_attachments() -> None:
    mail = OutgoingMail("a@b.example", "Hi", "Body", (Attachment("x.pdf", b"%PDF-1"),))

    message = build_mime(mail)

    assert [part.get_filename() for part in message.iter_attachments()] == ["x.pdf"]
    assert encode_for_gmail(mail)


def test_the_real_pdf_renderer_produces_a_pdf_with_unicode_punctuation() -> None:
    data = FpdfRenderer().render("Ada \u2013 CV", ["It\u2019s \u201cgood\u201d.", "Second"])

    assert data.startswith(b"%PDF")


@pytest.mark.parametrize("address", ["noreply@acme.example", "do-not-reply@acme.example"])
def test_no_reply_addresses_are_never_emailed(address: str) -> None:
    rig = Rig()

    assert rig.service.prepare(rig.job(email=address)).skipped_because


def test_when_no_role_is_open_only_a_speculative_email_is_drafted() -> None:
    rig = Rig()
    job = rig.job(apply_email_speculative=True)

    outcome = rig.service.prepare(job)

    record = rig.outbox.records[outcome.outbound_id]
    assert record.kind == EmailKind.SPECULATIVE
    assert record.subject == "CV for future AI / software roles - Ada Example"
    assert rig.writer.requests[0].speculative


def test_a_speculative_email_carries_the_cv_only() -> None:
    rig = Rig()
    outcome = rig.service.prepare(rig.job(apply_email_speculative=True))
    rig.service.approve(outcome.outbound_id)
    rig.clock.moment += timedelta(hours=2)

    rig.service.dispatch_due()

    mail = rig.mail.sent[0][1]
    assert [a.file_name for a in mail.attachments] == ["Ada_Lovelace_Example_CV.pdf"]


def test_a_company_gets_a_speculative_email_only_once_in_ninety_days() -> None:
    rig = Rig()
    rig.service.prepare(rig.job(apply_email_speculative=True))

    outcome = rig.service.prepare(rig.job(apply_email_speculative=True))

    assert "last 90 days" in outcome.skipped_because


def test_speculative_emails_are_limited_to_three_a_week() -> None:
    rig = Rig()
    for number in range(3):
        rig.service.prepare(
            rig.job(f"Co {number}", f"jobs@co{number}.example", apply_email_speculative=True)
        )

    outcome = rig.service.prepare(rig.job("Co 9", "jobs@co9.example", apply_email_speculative=True))

    assert "weekly limit" in outcome.skipped_because
