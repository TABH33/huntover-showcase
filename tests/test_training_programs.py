from datetime import UTC, datetime

import pytest

from app.adapters.email_categories import EmailCategory, JobListing
from app.adapters.email_classification import AiEmailClassifier, TemplateFirstClassifier
from app.adapters.mailbox import MailMessage
from app.core.errors import JobExcludedError
from app.core.training_programs import is_training_program
from app.db.models import ProfileData
from app.modules.email_watcher import InboxJobDiscovery
from app.modules.inbox import InboxService, NewJob
from app.modules.profile import ProfileService
from app.modules.scoring import ScoringService
from fakes import FakeFitScorer, FakeTaskAi, InMemoryJobRepository, InMemoryProfileRepository

PROGRAM_TITLE = "Start your Tech Career - Junior Engineer"


@pytest.mark.parametrize(
    ("title", "company", "sender"),
    [
        (PROGRAM_TITLE, "Anyone", ""),
        ("", "", "joe@trainco.example"),
        ("", "", "team@mail.bootcamp.example"),
        ("Engineer", "Trainco Pty Ltd", ""),
    ],
)
def test_training_programs_are_recognised(title: str, company: str, sender: str) -> None:
    assert is_training_program(title, company, sender)


def test_ordinary_jobs_and_senders_are_not_training_programs() -> None:
    assert not is_training_program("Software Engineer", "Acme Pty Ltd", "hr@acme.example")


def test_mail_from_a_training_program_is_other_and_never_reaches_a_model() -> None:
    ai = FakeTaskAi('{"category": "interview_invite"}')
    message = MailMessage("1", "joe@trainco.example", "Shortlisting", "", datetime.now(UTC))

    result = TemplateFirstClassifier(AiEmailClassifier(ai)).classify(message)

    assert result.category == EmailCategory.OTHER
    assert ai.requests == []


def test_training_programs_are_not_added_to_the_job_inbox() -> None:
    inbox = InboxService(InMemoryJobRepository())
    listings = [
        JobListing(title=PROGRAM_TITLE, company="Acme"),
        JobListing(title="Engineer", company="Acme"),
    ]

    added = InboxJobDiscovery(inbox).discover(listings, "seek_alert")

    assert added == 1


def test_training_programs_are_not_scored() -> None:
    profiles = ProfileService(InMemoryProfileRepository())
    profiles.save_profile(ProfileData(full_name="Ada", email="ada@example.com", skills=[]))
    inbox = InboxService(InMemoryJobRepository())
    job = inbox.add_job(NewJob(title=PROGRAM_TITLE, company="Acme"))

    with pytest.raises(JobExcludedError):
        ScoringService(profiles, inbox, FakeFitScorer()).score_job(job.id)


def test_excluded_jobs_are_hidden_by_default_and_shown_on_request() -> None:
    inbox = InboxService(InMemoryJobRepository())
    inbox.add_job(NewJob(title=PROGRAM_TITLE, company="Acme"))
    inbox.add_job(NewJob(title="Engineer", company="Acme"))

    assert [job.title for job in inbox.list_jobs()] == ["Engineer"]
    shown = inbox.list_jobs(include_excluded=True)
    assert [(job.excluded, job.excluded_reason) for job in shown] == [
        (True, "training program"),
        (False, ""),
    ]


def test_existing_matches_are_flagged_once_and_kept() -> None:
    repository = InMemoryJobRepository()
    repository.create(NewJob(title=PROGRAM_TITLE, company="Acme"))
    repository.create(NewJob(title="Engineer", company="Acme"))
    inbox = InboxService(repository)

    assert inbox.exclude_training_programs() == 1
    assert inbox.exclude_training_programs() == 0
    assert len(inbox.list_jobs(include_excluded=True)) == 2
