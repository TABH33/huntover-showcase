import pytest

from app.adapters.email_categories import EmailCategory
from app.adapters.email_templates import parse_template
from seek_emails import (
    ALERT,
    EXPIRED,
    INDEED_MATCH,
    INDEED_SUGGESTION,
    NOT_PROGRESSING,
    SEEK_ALERTS,
    SEEK_APPLICATIONS,
    SUBMITTED,
    build_message,
)

UNSUCCESSFUL = [
    ("Full Stack Developer", "EXAMPLE ARK PTY LTD"),
    ("Analyst Programmer", "Hallway Storage World"),
    ("Software Developer", "assetly.example Pty Ltd"),
]
CLOSED = [
    ("Software Developer", "Frankel Group"),
    ("Java Software Engineer", "Example Labs"),
]


def parse(sender: str, body: str):
    return parse_template(build_message(sender, "Subject", body))


@pytest.mark.parametrize(("role", "company"), UNSUCCESSFUL)
def test_unlikely_to_progress_is_a_rejection(role: str, company: str) -> None:
    result = parse(SEEK_APPLICATIONS, NOT_PROGRESSING.format(role=role, company=company))

    assert (result.category, result.company, result.role) == (
        EmailCategory.REJECTION,
        company,
        role,
    )


@pytest.mark.parametrize(("role", "company"), CLOSED)
def test_an_expired_job_is_closed_not_rejected(role: str, company: str) -> None:
    result = parse(SEEK_APPLICATIONS, EXPIRED.format(role=role, company=company))

    assert (result.category, result.company, result.role) == (EmailCategory.CLOSED, company, role)


def test_a_submission_notice_is_an_acknowledgement_with_company_role_and_link() -> None:
    body = SUBMITTED.format(role="AI & Automation Engineer", company="Hooli Digital")

    result = parse(SEEK_APPLICATIONS, body)

    assert result.category == EmailCategory.ACKNOWLEDGEMENT
    assert (result.company, result.role) == ("Hooli Digital", "AI & Automation Engineer")
    assert result.job_url == "https://www.seek.com.au/job/90000001"


def test_a_seek_email_with_an_unknown_layout_is_left_to_the_model() -> None:
    assert parse(SEEK_APPLICATIONS, "Your profile was viewed by an employer.") is None


def test_a_seek_alert_lists_every_job_and_is_never_an_invite() -> None:
    result = parse(SEEK_ALERTS, ALERT)

    assert result.category == EmailCategory.JOB_ALERT
    assert [(job.title, job.company, job.location) for job in result.listings] == [
        ("Support Analyst", "Acme Pty Ltd", "Sydney NSW"),
        ("Service Desk Lead", "Globex Ltd", "Parramatta, Sydney NSW"),
        ("Field Technician", "Initech", "Sydney NSW"),
    ]
    assert result.listings[0].url == "https://www.seek.com.au/job/90000011"


def test_an_indeed_suggestion_is_a_job_alert_whatever_the_language() -> None:
    result = parse(INDEED_MATCH, INDEED_SUGGESTION)

    assert result.category == EmailCategory.JOB_ALERT
    assert [(job.title, job.company, job.location) for job in result.listings] == [
        ("Web Developer", "Hooli Digital", "Sydney NSW")
    ]


def test_linkedin_job_alerts_list_jobs_and_social_mail_is_other() -> None:
    body = (
        "Your job alert\n\nData Analyst\nGlobex Ltd\nSydney, NSW\n\n"
        "https://www.linkedin.com/comm/jobs/view/123456?trk=x\n"
    )

    alert = parse("jobalerts-noreply@linkedin.com", body)
    social = parse("messages-noreply@linkedin.com", "Follow someone new")

    assert alert.category == EmailCategory.JOB_ALERT
    assert alert.listings[0].company == "Globex Ltd"
    assert alert.listings[0].url == "https://www.linkedin.com/jobs/view/123456"
    assert social.category == EmailCategory.OTHER


def test_senders_without_a_template_are_not_parsed() -> None:
    assert parse("hr@acme.example", "We would like to interview you.") is None
