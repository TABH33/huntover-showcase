from datetime import UTC, datetime

from app.adapters.email_classification import (
    AiEmailClassifier,
    JobListing,
    TemplateFirstClassifier,
)
from app.db.models import ApplicationStatus
from app.modules.email_watcher import (
    InboxJobDiscovery,
    MailTriage,
    ProposalRules,
    ProposalService,
    ReviewItem,
)
from app.modules.email_watcher.schemas import ProcessOutcome
from app.modules.inbox import InboxService
from app.modules.tracker import NewApplication, TrackerService
from fakes import (
    FakeTaskAi,
    InMemoryApplicationRepository,
    InMemoryJobRepository,
    InMemoryMailLedger,
)
from seek_emails import (
    ALERT,
    EXPIRED,
    NOT_PROGRESSING,
    SEEK_ALERTS,
    SEEK_APPLICATIONS,
    SUBMITTED,
    build_message,
)

RULES = ProposalRules(platform_domains=["seek.com.au"])


def review_item(identifier: int, category: str, day: int, **fields: str) -> ReviewItem:
    values = {
        "sender": SEEK_APPLICATIONS,
        "company_hint": "Acme Pty Ltd",
        "role_hint": "Support Analyst",
    } | fields
    return ReviewItem(
        id=identifier,
        provider="gmail",
        subject="s",
        excerpt="",
        category=category,
        received_at=datetime(2026, 12, day, tzinfo=UTC),
        **values,
    )


def service_for(
    items: list[ReviewItem],
) -> tuple[ProposalService, InMemoryMailLedger, TrackerService]:
    ledger = InMemoryMailLedger()
    ledger.review = items
    tracker = TrackerService(InMemoryApplicationRepository())
    return ProposalService(tracker, ledger, RULES), ledger, tracker


def test_a_submission_and_its_later_update_become_one_application() -> None:
    service, _, _ = service_for(
        [
            review_item(1, "acknowledgement", 16),
            review_item(
                2, "rejection", 18, company_hint="ACME PTY LTD", role_hint="Support analyst"
            ),
        ]
    )

    proposals = service.propose()

    assert len(proposals) == 1
    assert proposals[0].status == ApplicationStatus.REJECTED
    assert proposals[0].first_seen.day == 16
    assert proposals[0].review_ids == [1, 2]


def test_applied_date_comes_from_the_receipt_and_is_empty_for_a_closed_ad_alone() -> None:
    service, _, _ = service_for(
        [
            review_item(1, "acknowledgement", 16),
            review_item(2, "closed", 20, company_hint="Globex", role_hint="Lead"),
        ]
    )

    by_company = {proposal.company: proposal for proposal in service.propose()}

    assert by_company["Acme Pty Ltd"].applied_on.day == 16
    assert by_company["Globex"].applied_on is None


def test_accepted_closed_application_has_no_applied_date() -> None:
    service, _, tracker = service_for(
        [review_item(1, "closed", 20), review_item(2, "acknowledgement", 16, company_hint="B")]
    )

    service.accept_all()

    by_company = {item.company: item for item in tracker.list_applications(None)}
    assert by_company["Acme Pty Ltd"].applied_at is None
    assert by_company["B"].applied_at.day == 16


def test_a_closed_ad_after_a_submission_is_closed_but_never_undoes_a_rejection() -> None:
    service, _, _ = service_for(
        [
            review_item(1, "acknowledgement", 16),
            review_item(2, "closed", 17),
            review_item(3, "acknowledgement", 16, company_hint="Globex", role_hint="Lead"),
            review_item(4, "rejection", 17, company_hint="Globex", role_hint="Lead"),
            review_item(5, "closed", 18, company_hint="Globex", role_hint="Lead"),
        ]
    )

    statuses = {item.company: item.status for item in service.propose()}

    assert statuses == {
        "Acme Pty Ltd": ApplicationStatus.CLOSED,
        "Globex": ApplicationStatus.REJECTED,
    }


def test_emails_without_a_company_or_role_stay_in_the_review_list() -> None:
    service, _, _ = service_for([review_item(1, "acknowledgement", 16, company_hint="")])

    assert service.propose() == []


def test_platform_senders_give_no_contact_email_but_company_senders_do() -> None:
    service, _, _ = service_for(
        [
            review_item(1, "acknowledgement", 16),
            review_item(
                2, "interview_invite", 17, sender="hr@globex.example", company_hint="Globex"
            ),
        ]
    )

    emails = {item.company: item.contact_email for item in service.propose()}

    assert emails == {"Acme Pty Ltd": "", "Globex": "hr@globex.example"}


def test_accepting_creates_the_applications_and_clears_their_review_items() -> None:
    service, ledger, tracker = service_for(
        [review_item(1, "acknowledgement", 16, job_url="https://www.seek.com.au/job/1")]
    )

    created = service.accept_all()

    assert [(item.company, item.status, item.source) for item in created] == [
        ("Acme Pty Ltd", ApplicationStatus.APPLIED, "seek")
    ]
    assert tracker.list_applications(None)[0].url == "https://www.seek.com.au/job/1"
    assert ledger.list_review() == []


def test_a_job_alert_adds_each_listed_job_to_the_inbox_once() -> None:
    inbox = InboxService(InMemoryJobRepository())
    ledger = InMemoryMailLedger()
    tracker = TrackerService(InMemoryApplicationRepository())
    ai = FakeTaskAi('{"category": "other"}')
    triage = MailTriage(TemplateFirstClassifier(AiEmailClassifier(ai)), tracker, ledger)
    triage = triage.with_discovery(InboxJobDiscovery(inbox))
    message = build_message(SEEK_ALERTS, "3 new jobs for support", ALERT)

    first = triage.process("gmail", message)
    second = triage.process("gmail", message)

    assert first.outcome == ProcessOutcome.DISCOVERED
    assert (first.jobs_found, second.jobs_found) == (3, 0)
    assert {job.source for job in inbox.list_jobs()} == {"seek_alert"}
    assert ledger.review == []


def test_a_known_template_updates_a_matching_application_without_a_model() -> None:
    ledger = InMemoryMailLedger()
    tracker = TrackerService(InMemoryApplicationRepository())
    created = tracker.record_application(
        NewApplication(title="Analyst", company="Acme Pty Ltd", status=ApplicationStatus.APPLIED)
    )
    triage = MailTriage(
        TemplateFirstClassifier(AiEmailClassifier(FakeTaskAi("{}"))), tracker, ledger
    )
    body = NOT_PROGRESSING.format(role="Analyst", company="Acme Pty Ltd")

    triage.process("gmail", build_message(SEEK_APPLICATIONS, "Application update", body))

    assert tracker.get_application(created.id).status == ApplicationStatus.REJECTED


def test_expired_and_submitted_notices_wait_in_review_until_an_application_exists() -> None:
    ledger = InMemoryMailLedger()
    tracker = TrackerService(InMemoryApplicationRepository())
    triage = MailTriage(
        TemplateFirstClassifier(AiEmailClassifier(FakeTaskAi("{}"))), tracker, ledger
    )

    triage.process(
        "gmail", build_message(SEEK_APPLICATIONS, "s", SUBMITTED.format(role="Dev", company="Acme"))
    )
    triage.process(
        "gmail", build_message(SEEK_APPLICATIONS, "e", EXPIRED.format(role="Dev", company="Acme"))
    )

    assert [item.category for item in ledger.review] == ["acknowledgement", "closed"]


def test_a_listing_whose_link_is_already_in_the_inbox_is_skipped_not_fatal() -> None:
    inbox = InboxService(InMemoryJobRepository())
    discovery = InboxJobDiscovery(inbox)
    first = JobListing(title="Support Analyst", company="Acme", url="https://x.example/1")
    renamed = JobListing(title="Support Analyst II", company="Acme Pty", url="https://x.example/1")

    added = discovery.discover([first, renamed], "seek_alert")

    assert added == 1


def test_placeholders_and_web_addresses_are_not_proposed() -> None:
    service, _, _ = service_for(
        [
            review_item(1, "acknowledgement", 16, role_hint="job seeker"),
            review_item(2, "acknowledgement", 16, company_hint="jobadder.com"),
            review_item(3, "acknowledgement", 16, role_hint="Job title"),
        ]
    )

    assert service.propose() == []
