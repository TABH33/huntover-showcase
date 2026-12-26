from datetime import UTC, datetime

from app.adapters.email_classification import EmailCategory, EmailClassification
from app.adapters.mailbox import MailMessage
from app.db.models import ApplicationStatus
from app.modules.email_watcher.matcher import build_evidence, match_application
from app.modules.email_watcher.status_rules import decide_change
from app.modules.tracker import TrackedApplication


def application(identifier: int, company: str, title: str, **fields: str) -> TrackedApplication:
    return TrackedApplication(
        id=identifier,
        title=title,
        company=company,
        url="",
        source="",
        status=ApplicationStatus.APPLIED,
        next_step="",
        contact_email=fields.get("contact", ""),
        follow_up_on=None,
        applied_at=None,
    )


def find(applications, sender: str, subject: str, **hints: str):
    message = MailMessage("1", sender, subject, "", datetime(2026, 12, 20, tzinfo=UTC))
    classification = EmailClassification(category=EmailCategory.OTHER, **hints)
    return match_application(build_evidence(classification, message), applications)


def test_company_named_by_the_classifier_matches() -> None:
    applications = [application(1, "Example Studio Pty Ltd", "Programmer")]

    assert find(applications, "hr@ats.example", "Update", company="Example Studio").id == 1


def test_company_named_in_the_subject_matches() -> None:
    applications = [
        application(1, "Example Studio", "Programmer"),
        application(2, "Other Co", "QA"),
    ]

    assert find(applications, "hr@ats.example", "Your application to Example Studio").id == 1


def test_sender_on_the_domain_we_applied_to_matches() -> None:
    applications = [
        application(1, "Acme", "Dev", contact="jobs@acme.example"),
        application(2, "Beta", "Dev"),
    ]

    assert find(applications, "sarah@acme.example", "Hello").id == 1


def test_role_separates_two_applications_at_one_company() -> None:
    applications = [
        application(1, "Acme", "Backend Engineer"),
        application(2, "Acme", "Game Designer"),
    ]

    matched = find(applications, "hr@acme.example", "Acme: Game Designer", role="Game Designer")

    assert matched.id == 2


def test_two_equally_likely_applications_are_not_guessed() -> None:
    applications = [application(1, "Acme", "Engineer"), application(2, "Acme", "Engineer")]

    assert find(applications, "hr@ats.example", "Acme update") is None


def test_unrelated_email_matches_nothing() -> None:
    applications = [application(1, "Acme", "Dev")]

    assert find(applications, "hr@ats.example", "Weekly newsletter") is None


def test_role_alone_is_not_enough_to_match() -> None:
    applications = [application(1, "Acme", "Game Designer")]

    assert (
        find(applications, "hr@ats.example", "Game Designer opening", role="Game Designer") is None
    )


def test_each_category_maps_to_its_status() -> None:
    expected = {
        EmailCategory.REJECTION: ApplicationStatus.REJECTED,
        EmailCategory.INTERVIEW_INVITE: ApplicationStatus.INTERVIEW,
        EmailCategory.ASSESSMENT: ApplicationStatus.ASSESSMENT,
        EmailCategory.OFFER: ApplicationStatus.OFFER,
        EmailCategory.ACKNOWLEDGEMENT: ApplicationStatus.WAITING,
    }

    for category, status in expected.items():
        current = (
            ApplicationStatus.INTERVIEW
            if category == EmailCategory.REJECTION
            else ApplicationStatus.APPLIED
        )
        assert decide_change(category, current).status == status


def test_other_emails_change_nothing() -> None:
    assert decide_change(EmailCategory.OTHER, ApplicationStatus.APPLIED) is None


def test_an_acknowledgement_never_downgrades_an_advanced_application() -> None:
    assert decide_change(EmailCategory.ACKNOWLEDGEMENT, ApplicationStatus.INTERVIEW) is None


def test_no_change_is_proposed_when_the_status_already_matches() -> None:
    assert decide_change(EmailCategory.REJECTION, ApplicationStatus.REJECTED) is None
