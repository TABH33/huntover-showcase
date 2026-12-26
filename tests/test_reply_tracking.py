from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet

from app.adapters.email_classification import EmailCategory, EmailClassification
from app.adapters.gmail_reader import build_search
from app.adapters.mailbox import MailMessage, MailQuery
from app.adapters.secret_cipher import FernetCipher
from app.db.models import ApplicationStatus
from app.modules.email_watcher import (
    ConnectionService,
    ConnectionStores,
    MailTriage,
    ReplyScan,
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

APPLIED_AT = datetime(2026, 12, 14, tzinfo=UTC)
CONTACT = "jake@recruit.example"
RULES = SyncRules(job_sender_domains=["seek.com.au"], lookback_days=30, max_messages=50)


def inbound(identifier: str, hours_after: int = 24, sender: str = CONTACT) -> MailMessage:
    return MailMessage(identifier, sender, "Your application", "Hi there", moment(hours_after))


def outbound(identifier: str, hours_after: int = 48, to: str = CONTACT) -> MailMessage:
    return MailMessage(identifier, "me@example.com", "Hello", "Thanks", moment(hours_after), "", to)


def moment(hours_after: int) -> datetime:
    return APPLIED_AT + timedelta(hours=hours_after)


class Rig:
    def __init__(self, messages: list[MailMessage], answers: dict | None = None) -> None:
        self.reader = FakeMailboxReader(messages=messages)
        store = InMemoryConnectionStore()
        cipher = FernetCipher(Fernet.generate_key().decode())
        store.save("gmail", cipher.encrypt("token"))
        stores = ConnectionStores(store, InMemoryAuthorizationStore())
        self.connections = ConnectionService(stores, {"gmail": self.reader}, cipher)
        self.tracker = TrackerService(InMemoryApplicationRepository())
        self.classifier = FakeEmailClassifier(answers or {})
        self.triage = MailTriage(self.classifier, self.tracker, InMemoryMailLedger())
        self.sync = SyncService(self.connections, self.triage, RULES)
        self.scan = ReplyScan(self.connections, self.tracker)

    def apply(self, contact: str = CONTACT, status=ApplicationStatus.APPLIED) -> int:
        new = NewApplication(
            title="Developer",
            company="Recruit",
            status=status,
            contact_email=contact,
            applied_at=APPLIED_AT,
        )
        return self.tracker.record_application(new).id


def test_the_owners_reply_to_the_employer_marks_the_application_replied() -> None:
    rig = Rig([outbound("s1")])
    application_id = rig.apply()

    report = rig.scan.scan(frozenset())

    application = rig.tracker.get_application(application_id)
    assert report.already_replied == 1
    assert application.status == ApplicationStatus.WAITING
    assert application.next_step == "Replied, awaiting response"
    assert application.last_exchange_at == moment(48)


def test_a_message_from_the_employer_is_recorded_as_an_exchange() -> None:
    rig = Rig([inbound("m1")])
    application_id = rig.apply()

    report = rig.scan.scan(frozenset())

    application = rig.tracker.get_application(application_id)
    assert report.employer_wrote == 1
    assert application.employer_activity_at == moment(24)
    assert application.last_exchange_at == moment(24)


def test_our_own_application_email_is_not_counted_as_a_reply() -> None:
    rig = Rig([outbound("own-1", hours_after=1)])
    application_id = rig.apply()

    report = rig.scan.scan(frozenset({"own-1"}))

    assert report.already_replied == 0
    assert rig.tracker.get_application(application_id).last_exchange_at is None


def test_an_application_without_a_contact_email_is_not_scanned() -> None:
    rig = Rig([outbound("s1")])
    rig.apply(contact="")

    assert rig.scan.scan(frozenset()).checked == 0


def test_the_scan_reads_sent_mail_addressed_to_the_contacts() -> None:
    rig = Rig([])
    rig.apply()

    rig.scan.scan(frozenset())

    sent_query = next(query for query in rig.reader.queries if query.sent)
    assert sent_query.recipients == (CONTACT,)


def test_the_gmail_search_for_sent_mail_lists_the_recipients() -> None:
    query = MailQuery(APPLIED_AT, (), 10, sent=True, recipients=("a@x.example", "b@y.example"))

    search = build_search(query)

    assert search.endswith("to:(a@x.example OR b@y.example)")
    assert search.startswith("in:sent after:")


def test_triage_records_an_exchange_for_a_real_employer_message() -> None:
    subject = "Next steps"
    message = MailMessage("m1", CONTACT, subject, "Hi", moment(24))
    answers = {
        subject: EmailClassification(category=EmailCategory.EMPLOYER_ACTIVITY, company="Recruit")
    }
    rig = Rig([message], answers)
    application_id = rig.apply()

    rig.sync.sync()

    assert rig.tracker.get_application(application_id).last_exchange_at == moment(24)


def test_triage_ignores_an_automatic_acknowledgement_as_an_exchange() -> None:
    subject = "We received your application"
    message = MailMessage("m1", CONTACT, subject, "Hi", moment(1))
    answers = {
        subject: EmailClassification(category=EmailCategory.ACKNOWLEDGEMENT, company="Recruit")
    }
    rig = Rig([message], answers)
    application_id = rig.apply()

    rig.sync.sync()

    assert rig.tracker.get_application(application_id).last_exchange_at is None


def test_an_automatic_acknowledgement_from_the_employer_is_not_a_reply() -> None:
    message = MailMessage("m1", CONTACT, "Application received", "Thanks", moment(1))
    rig = Rig([message])
    application_id = rig.apply()

    report = rig.scan.scan(frozenset())

    assert report.employer_wrote == 0
    assert rig.tracker.get_application(application_id).employer_activity_at is None
