from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet

from app.adapters.email_classification import EmailCategory, EmailClassification
from app.adapters.mailbox import MailMessage
from app.adapters.secret_cipher import FernetCipher
from app.core.errors import AiReplyError, MailAccessError
from app.db.models import ApplicationStatus, ChangeSource
from app.modules.email_watcher import (
    ConnectionService,
    ConnectionStores,
    MailTriage,
    SyncRules,
    SyncService,
)
from app.modules.tracker import NewApplication, TrackerService
from fakes import (
    FakeEmailClassifier,
    FakeMailboxReader,
    InMemoryApplicationRepository,
    InMemoryAuthorizationStore,
    InMemoryConnectionStore,
    InMemoryMailLedger,
)

RECEIVED = datetime(2026, 12, 20, tzinfo=UTC)
RULES = SyncRules(job_sender_domains=["seek.com.au"], lookback_days=14, max_messages=50)


def mail(identifier: str, sender: str, subject: str) -> MailMessage:
    return MailMessage(identifier, sender, subject, "text", RECEIVED)


def classification(category: EmailCategory, company: str = "") -> EmailClassification:
    return EmailClassification(category=category, company=company)


class Rig:
    def __init__(self, messages: list[MailMessage], answers: dict) -> None:
        self.reader = FakeMailboxReader(messages=messages)
        self.connection_store = InMemoryConnectionStore()
        self.cipher = FernetCipher(Fernet.generate_key().decode())
        self.connection_store.save("gmail", self.cipher.encrypt("token"))
        stores = ConnectionStores(self.connection_store, InMemoryAuthorizationStore())
        connections = ConnectionService(stores, {"gmail": self.reader}, self.cipher)
        self.tracker = TrackerService(InMemoryApplicationRepository())
        self.ledger = InMemoryMailLedger()
        self.classifier = FakeEmailClassifier(answers)
        triage = MailTriage(self.classifier, self.tracker, self.ledger).with_platform_domains(
            RULES.job_sender_domains
        )
        self.service = SyncService(connections, triage, RULES)

    def apply_to(self, company: str, title: str = "Developer", **fields: object) -> int:
        new = NewApplication(
            title=title, company=company, status=ApplicationStatus.APPLIED, **fields
        )
        return self.tracker.record_application(new).id


def test_a_rejection_email_updates_the_application_and_records_history() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "Update from Acme")],
        {"Update from Acme": classification(EmailCategory.REJECTION, "Acme")},
    )
    application_id = rig.apply_to("Acme")

    report = rig.service.sync()

    assert report.updated == 1
    assert rig.tracker.get_application(application_id).status == ApplicationStatus.REJECTED
    event = rig.tracker.list_history(application_id)[-1]
    assert (event.source, event.from_status) == (ChangeSource.EMAIL, "applied")
    assert "Update from Acme" in event.note


def test_employer_activity_flags_the_application_without_changing_its_status() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "Acme viewed")],
        {"Acme viewed": classification(EmailCategory.EMPLOYER_ACTIVITY, "Acme")},
    )
    application_id = rig.apply_to("Acme")

    rig.service.sync()

    flagged = rig.tracker.get_application(application_id)
    assert flagged.status == ApplicationStatus.APPLIED
    assert flagged.employer_activity_at == RECEIVED
    assert "Acme viewed" in flagged.next_step


def test_employer_activity_keeps_the_sender_and_the_first_two_lines_of_the_message() -> None:
    body = "Hi, thanks for applying.\n\nWe will book a chat.\nThird line is dropped."
    message = MailMessage("m1", "sam@acme.example", "Acme viewed", body, RECEIVED)
    rig = Rig([message], {"Acme viewed": classification(EmailCategory.EMPLOYER_ACTIVITY, "Acme")})
    application_id = rig.apply_to("Acme")

    rig.service.sync()

    flagged = rig.tracker.get_application(application_id)
    assert flagged.activity_sender == "sam@acme.example"
    assert flagged.activity_excerpt == "Hi, thanks for applying.\nWe will book a chat."


def test_an_assessment_email_moves_the_application_to_the_assessment_stage() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "Your assessment")],
        {"Your assessment": classification(EmailCategory.ASSESSMENT, "Acme")},
    )
    application_id = rig.apply_to("Acme")

    rig.service.sync()

    assert rig.tracker.get_application(application_id).status == ApplicationStatus.ASSESSMENT


def test_the_sender_of_a_matched_reply_becomes_the_contact_for_the_application() -> None:
    rig = Rig(
        [mail("m1", "hr@acme.example", "Unfortunately")],
        {"Unfortunately": classification(EmailCategory.REJECTION, "Acme")},
    )
    application_id = rig.apply_to("Acme")

    rig.service.sync()

    assert rig.tracker.get_application(application_id).contact_email == "hr@acme.example"


def test_a_platform_sender_is_not_learned_as_the_contact() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "Unfortunately")],
        {"Unfortunately": classification(EmailCategory.REJECTION, "Acme")},
    )
    application_id = rig.apply_to("Acme")

    rig.service.sync()

    assert rig.tracker.get_application(application_id).contact_email == ""


def test_an_interview_invite_sets_the_next_step() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "Interview")],
        {"Interview": classification(EmailCategory.INTERVIEW_INVITE, "Acme")},
    )
    application_id = rig.apply_to("Acme")

    rig.service.sync()

    updated = rig.tracker.get_application(application_id)
    assert updated.status == ApplicationStatus.INTERVIEW
    assert "interview" in updated.next_step.lower()


def test_an_unmatched_job_email_goes_to_the_review_list() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "Offer")],
        {"Offer": classification(EmailCategory.OFFER, "Nobody Inc")},
    )
    rig.apply_to("Acme")

    report = rig.service.sync()

    assert report.sent_to_review == 1
    assert [item.subject for item in rig.ledger.list_review()] == ["Offer"]


def test_unmatched_job_alerts_are_dropped_not_stored() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "20 new jobs")],
        {"20 new jobs": classification(EmailCategory.OTHER)},
    )

    report = rig.service.sync()

    assert (report.ignored, report.sent_to_review) == (1, 0)
    assert rig.ledger.list_review() == []


def test_mail_from_other_senders_is_never_classified_or_stored() -> None:
    rig = Rig([mail("m1", "friend@example.org", "Dinner?")], {})

    report = rig.service.sync()

    assert (report.fetched, report.job_related) == (1, 0)
    assert rig.classifier.seen == []
    assert rig.ledger.processed == set()


def test_a_message_is_only_processed_once() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "Update")],
        {"Update": classification(EmailCategory.REJECTION, "Acme")},
    )
    rig.apply_to("Acme")

    rig.service.sync()
    second = rig.service.sync()

    assert second.job_related == 0
    assert rig.classifier.seen == ["Update"]


def test_replies_from_the_address_we_applied_to_are_read() -> None:
    rig = Rig(
        [mail("m1", "sarah@acme.example", "Hello")],
        {"Hello": classification(EmailCategory.ACKNOWLEDGEMENT)},
    )
    application_id = rig.apply_to("Acme", contact_email="jobs@acme.example")

    rig.service.sync()

    assert rig.tracker.get_application(application_id).status == ApplicationStatus.WAITING


def test_an_unreadable_classification_is_counted_and_retried_next_time() -> None:
    rig = Rig([mail("m1", "noreply@seek.com.au", "Update")], {"Update": AiReplyError("bad json")})

    report = rig.service.sync()

    assert report.failed == 1
    assert rig.ledger.processed == set()
    assert rig.connection_store.find("gmail").last_synced_at is None


def test_a_mailbox_failure_is_reported_without_stopping_the_sync() -> None:
    rig = Rig([], {})
    rig.reader.failure = MailAccessError("token expired")

    report = rig.service.sync()

    assert report.problems == ["gmail: token expired"]


def test_the_first_sync_looks_back_by_the_configured_days() -> None:
    rig = Rig([], {})

    rig.service.sync()

    since = rig.reader.queries[0].since
    assert timedelta(days=13) < datetime.now(UTC) - since < timedelta(days=15)


def test_the_refreshed_token_is_saved_encrypted() -> None:
    rig = Rig([], {})

    rig.service.sync()

    stored = rig.connection_store.find("gmail").encrypted_token
    assert "token" not in stored
    assert rig.cipher.decrypt(stored) == "token+refreshed"


@pytest.mark.parametrize("sender", ["noreply@seek.com.au"])
def test_the_search_sent_to_the_mailbox_lists_only_job_senders(sender: str) -> None:
    rig = Rig([], {})
    rig.apply_to("Acme", contact_email="jobs@acme.example")

    rig.service.sync()

    assert set(rig.reader.queries[0].sender_patterns) == {"seek.com.au", "acme.example"}


def test_the_report_lists_what_each_email_was_classified_as() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "Update from Acme")],
        {
            "Update from Acme": EmailClassification(
                category=EmailCategory.REJECTION, company="Acme", role="Developer"
            )
        },
    )
    rig.apply_to("Acme")

    item = rig.service.sync().items[0]

    assert (item.category, item.company, item.role, item.outcome.value) == (
        "rejection",
        "Acme",
        "Developer",
        "updated",
    )


def test_review_items_are_resolved_once_the_application_exists() -> None:
    rig = Rig(
        [mail("m1", "noreply@seek.com.au", "Rejected")],
        {"Rejected": classification(EmailCategory.REJECTION, "Acme")},
    )
    rig.service.sync()
    application_id = rig.apply_to("Acme")
    triage = MailTriage(rig.classifier, rig.tracker, rig.ledger)

    resolved = triage.rematch_review()

    assert resolved == 1
    assert rig.ledger.list_review() == []
    assert rig.tracker.get_application(application_id).status == ApplicationStatus.REJECTED


def test_employer_message_and_name_replace_the_relay_sender_and_template_text() -> None:
    body = "body"
    subject = "Acme Recruit has responded to your application for Developer"
    message = MailMessage("m1", "noreply@seek.com.au", subject, "junk", RECEIVED, body)
    rig = Rig(
        [message],
        {
            subject: EmailClassification(
                category=EmailCategory.EMPLOYER_ACTIVITY,
                company="Acme Recruit",
                employer_name="Jordan Vale",
                employer_message="Hi Sam,\nAre you able to work on site?",
            )
        },
    )
    application_id = rig.apply_to("Acme Recruit")

    rig.service.sync()

    flagged = rig.tracker.get_application(application_id)
    assert flagged.activity_sender == "Jordan Vale"
    assert flagged.activity_excerpt == "Hi Sam,\nAre you able to work on site?"


def sent_reply(subject: str, recipient: str, moment: datetime) -> MailMessage:
    return MailMessage("s1", "me@example.test", subject, "ok", moment, recipient=recipient)


def test_a_sent_reply_to_an_employer_message_marks_the_application_replied() -> None:
    subject = "Acme Recruit has responded to your application for Developer"
    activity = MailMessage("m1", "noreply@seek.com.au", subject, "t", RECEIVED)
    reply = sent_reply(
        "Re: " + subject, "jordan@acmerecruit.example", RECEIVED + timedelta(hours=2)
    )
    rig = Rig(
        [activity, reply],
        {subject: classification(EmailCategory.EMPLOYER_ACTIVITY, "Acme Recruit")},
    )
    application_id = rig.apply_to("Acme Recruit")

    report = rig.service.sync()

    replied = rig.tracker.get_application(application_id)
    assert report.replies_found == 1
    assert replied.employer_activity_at is None
    assert "awaiting response" in replied.next_step


def test_a_reply_sent_before_the_employer_message_does_not_clear_it() -> None:
    subject = "Acme Recruit has responded to your application for Developer"
    activity = MailMessage("m1", "noreply@seek.com.au", subject, "t", RECEIVED)
    reply = sent_reply("Re: " + subject, "jordan@acmerecruit.example", RECEIVED - timedelta(days=1))
    rig = Rig(
        [activity, reply],
        {subject: classification(EmailCategory.EMPLOYER_ACTIVITY, "Acme Recruit")},
    )
    application_id = rig.apply_to("Acme Recruit")

    rig.service.sync()

    assert rig.tracker.get_application(application_id).employer_activity_at == RECEIVED


class RecordingBounceHandler:
    def __init__(self) -> None:
        self.addresses: list[str] = []

    def mark_bounced(self, address: str, detail: str) -> int:
        self.addresses.append(address)
        return 1


def test_a_delivery_failure_notice_marks_the_failed_address_as_bounced() -> None:
    notice = MailMessage(
        message_id="bounce-1",
        sender="Mail Delivery Subsystem <mailer-daemon@googlemail.com>",
        subject="Delivery Status Notification (Failure)",
        excerpt="",
        received_at=datetime(2026, 12, 20, tzinfo=UTC),
        body="Your message wasn't delivered to hr@company.example because the address "
        "couldn't be found.",
    )
    rig = Rig([notice], {})
    handler = RecordingBounceHandler()

    report = rig.service.with_bounce_handler(handler).sync()

    assert handler.addresses == ["hr@company.example"]
    assert report.bounces_found == 1
