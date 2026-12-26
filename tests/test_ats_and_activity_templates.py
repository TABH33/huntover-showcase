from datetime import UTC, datetime

import pytest

from app.adapters.email_categories import EmailCategory
from app.adapters.email_templates import parse_template
from app.adapters.mailbox import MailMessage
from seek_emails import EMPLOYER_RESPONDED

JOBADDER_TEXT = (
    "Hi Sam,\n\nThank you for considering {company} as your next employer. We have received "
    "your application for our {role} role and are reviewing it.\n\nBest Wishes"
)
REJECTION_TEXT = "Thank you for your application. Unfortunately we will not be progressing."


def build(sender: str, subject: str, body: str = "") -> MailMessage:
    return MailMessage("1", sender, subject, "", datetime(2026, 12, 16, tzinfo=UTC), body)


def test_seek_employer_response_is_employer_activity() -> None:
    result = parse_template(
        build(
            "noreply@seek.com.au",
            "Acme Recruit has responded to your application for Support Analyst",
        )
    )

    assert (result.category, result.company, result.role) == (
        EmailCategory.EMPLOYER_ACTIVITY,
        "Acme Recruit",
        "Support Analyst",
    )


def test_seek_employer_view_is_employer_activity() -> None:
    result = parse_template(
        build("noreply@s.seek.com.au", "Acme has viewed your application for Support Analyst")
    )

    assert result.category == EmailCategory.EMPLOYER_ACTIVITY


def test_seek_profile_nudges_are_other() -> None:
    result = parse_template(
        build("noreply@email.seek.com.au", "Sam, your profile is almost there!", "Hi")
    )

    assert result.category == EmailCategory.OTHER


def test_jobadder_receipt_names_company_and_role() -> None:
    body = JOBADDER_TEXT.format(company="Acme Pty Ltd", role="Support Analyst")

    result = parse_template(build("noreply@jobadder.com", "Thank you", body))

    assert (result.category, result.company, result.role) == (
        EmailCategory.ACKNOWLEDGEMENT,
        "Acme Pty Ltd",
        "Support Analyst",
    )


def test_jobadder_subject_with_company_and_role_is_used_when_the_text_repeats_the_role() -> None:
    body = "Thank you for your interest in our current AI Engineer vacancy."

    result = parse_template(build("noreply@jobadder.com", "Globex - AI Engineer", body))

    assert (result.company, result.role) == ("Globex", "AI Engineer")


@pytest.mark.parametrize(
    ("sender", "subject", "company"),
    [
        ("notification@smartrecruiters.com", "Thank you for applying to Initech", "Initech"),
        ("no-reply@ashbyhq.com", "Thank you Sam for applying to Hooli!", "Hooli"),
    ],
)
def test_ats_receipts_name_the_company(sender: str, subject: str, company: str) -> None:
    result = parse_template(build(sender, subject, "We have received your application."))

    assert (result.category, result.company) == (EmailCategory.ACKNOWLEDGEMENT, company)


def test_an_ats_rejection_is_left_to_the_model() -> None:
    message = build("noreply@jobadder.com", "Your application", REJECTION_TEXT)

    assert parse_template(message) is None


def test_other_senders_are_left_to_the_model() -> None:
    assert parse_template(build("hr@acme.example", "Thank you for applying", "x")) is None


def test_seek_employer_response_carries_the_sender_name_and_message() -> None:
    result = parse_template(
        build(
            "noreply@seek.com.au",
            "Acme Recruit has responded to your application for Support Analyst",
            EMPLOYER_RESPONDED,
        )
    )

    assert result.employer_name == "Jordan Vale"
    assert result.employer_message.startswith("Hi Sam,")
    assert "able to work on site?" in result.employer_message
    assert "receiving this" not in result.employer_message
