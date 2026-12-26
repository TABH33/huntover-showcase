import pytest

from app.adapters.fit_scoring import AiFitScorer, FitScore
from app.core.errors import AiReplyError, JobNotFoundError, ProfileNotFoundError
from app.db.models import ProfileData
from app.modules.ai.service import parse_json_reply
from app.modules.inbox import InboxService, NewJob
from app.modules.profile import ProfileService
from app.modules.scoring import ScoringService
from fakes import (
    FakeFitScorer,
    FakeTaskAi,
    InMemoryJobRepository,
    InMemoryProfileRepository,
)

FULL_AD = "Write and test programs in Python every day. " * 20


def build_scoring_service() -> tuple[ScoringService, InboxService, FakeFitScorer]:
    profiles = ProfileService(InMemoryProfileRepository())
    profiles.save_profile(ProfileData(full_name="Ada", email="ada@example.com", skills=["python"]))
    inbox = InboxService(InMemoryJobRepository())
    scorer = FakeFitScorer()
    return ScoringService(profiles, inbox, scorer), inbox, scorer


def test_scoring_a_job_stores_the_score_on_it() -> None:
    service, inbox, _ = build_scoring_service()
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio", description=FULL_AD))

    service.score_job(job.id)

    assert inbox.get_job(job.id).fit_score == 82


def test_scorer_receives_profile_skills_and_job_title() -> None:
    service, inbox, scorer = build_scoring_service()
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))

    service.score_job(job.id)

    profile_text, job_text = scorer.received[0]
    assert "python" in profile_text
    assert "Programmer" in job_text


def test_scoring_an_unknown_job_is_reported() -> None:
    service, _, _ = build_scoring_service()

    with pytest.raises(JobNotFoundError):
        service.score_job(99)


def test_scoring_without_a_profile_is_reported() -> None:
    inbox = InboxService(InMemoryJobRepository())
    job = inbox.add_job(NewJob(title="Programmer", company="Example Studio"))
    service = ScoringService(ProfileService(InMemoryProfileRepository()), inbox, FakeFitScorer())

    with pytest.raises(ProfileNotFoundError):
        service.score_job(job.id)


def test_reply_wrapped_in_text_is_parsed() -> None:
    reply = 'Here you go: {"score": 70, "reasons": ["a"], "missing_skills": []} Thanks.'

    assert parse_json_reply(reply, FitScore).score == 70


def test_reply_without_json_is_rejected() -> None:
    with pytest.raises(AiReplyError):
        parse_json_reply("I cannot rate this job.", FitScore)


def test_reply_with_out_of_range_score_is_rejected() -> None:
    with pytest.raises(AiReplyError):
        parse_json_reply('{"score": 140, "reasons": [], "missing_skills": []}', FitScore)


def test_ai_fit_scorer_sends_candidate_and_job_and_reads_the_reply() -> None:
    client = FakeTaskAi('{"score": 64, "reasons": ["ok"], "missing_skills": []}')

    fit = AiFitScorer(client).score("Skills: python", "Title: Programmer")

    assert fit.score == 64
    assert "Skills: python" in client.prompts[0]
    assert "Title: Programmer" in client.prompts[0]
