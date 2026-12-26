from datetime import UTC, datetime

import pytest

from app.adapters.email_classification import AiEmailClassifier, EmailCategory
from app.adapters.mailbox import MailMessage
from app.core.errors import AiReplyError
from fakes import FakeTaskAi

MESSAGE = MailMessage(
    "1", "talent@acme.example", "Interview", "Can we talk?", datetime(2026, 12, 20, tzinfo=UTC)
)


def test_a_valid_reply_becomes_a_classification() -> None:
    ai = FakeTaskAi('{"category": "interview_invite", "company": "Acme", "role": "Developer"}')

    result = AiEmailClassifier(ai).classify(MESSAGE)

    assert (result.category, result.company, result.role) == (
        EmailCategory.INTERVIEW_INVITE,
        "Acme",
        "Developer",
    )


def test_category_wording_is_normalised() -> None:
    ai = FakeTaskAi('{"category": "Interview Invite"}')

    assert AiEmailClassifier(ai).classify(MESSAGE).category == EmailCategory.INTERVIEW_INVITE


def test_an_unknown_category_is_rejected() -> None:
    with pytest.raises(AiReplyError):
        AiEmailClassifier(FakeTaskAi('{"category": "spam"}')).classify(MESSAGE)


def test_the_prompt_carries_sender_subject_and_text() -> None:
    ai = FakeTaskAi('{"category": "other"}')

    AiEmailClassifier(ai).classify(MESSAGE)

    assert all(
        part in ai.prompts[0] for part in ("talent@acme.example", "Interview", "Can we talk?")
    )
