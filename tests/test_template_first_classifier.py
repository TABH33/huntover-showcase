from app.adapters.email_categories import EmailCategory
from app.adapters.email_classification import AiEmailClassifier, TemplateFirstClassifier
from fakes import FakeTaskAi
from seek_emails import (
    INDEED_MATCH,
    INDEED_SUGGESTION,
    NOT_PROGRESSING,
    SEEK_APPLICATIONS,
    build_message,
)


def test_a_known_template_never_reaches_a_model() -> None:
    ai = FakeTaskAi('{"category": "interview_invite"}')
    body = NOT_PROGRESSING.format(role="Developer", company="EXAMPLE ARK PTY LTD")

    result = TemplateFirstClassifier(AiEmailClassifier(ai)).classify(
        build_message(SEEK_APPLICATIONS, "Application update", body)
    )

    assert result.category == EmailCategory.REJECTION
    assert ai.requests == []


def test_a_job_suggestion_cannot_become_an_interview_invite() -> None:
    ai = FakeTaskAi('{"category": "interview_invite"}')

    result = TemplateFirstClassifier(AiEmailClassifier(ai)).classify(
        build_message(INDEED_MATCH, "Web Developer na empresa Hooli", INDEED_SUGGESTION)
    )

    assert result.category == EmailCategory.JOB_ALERT
    assert ai.requests == []


def test_alert_senders_without_a_template_are_still_job_alerts() -> None:
    ai = FakeTaskAi('{"category": "interview_invite"}')

    result = TemplateFirstClassifier(AiEmailClassifier(ai)).classify(
        build_message("alerts@jora.com", "New jobs", "Three jobs for you")
    )

    assert result.category == EmailCategory.JOB_ALERT


def test_a_rejection_found_by_the_fast_model_is_checked_by_the_stronger_one() -> None:
    ai = FakeTaskAi(['{"category": "rejection", "company": "Acme"}', '{"category": "other"}'])

    result = AiEmailClassifier(ai).classify(build_message("hr@acme.example", "Update", "Hello"))

    assert result.category == EmailCategory.OTHER
    assert [request.task.value for request in ai.requests] == [
        "email_classification",
        "email_confirmation",
    ]


def test_a_harmless_category_is_not_checked_twice() -> None:
    ai = FakeTaskAi('{"category": "acknowledgement"}')

    AiEmailClassifier(ai).classify(build_message("hr@acme.example", "Thanks", "Received"))

    assert len(ai.requests) == 1
