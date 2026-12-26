import pytest

from app.adapters.fit_scoring import FitScore
from app.core.errors import AiReplyError, JobExcludedError
from app.db.models import ProfileData
from app.modules.inbox import InboxService, NewJob
from app.modules.profile import ProfileService
from app.modules.scoring import ScoringRules, ScoringService
from fakes import InMemoryJobRepository, InMemoryProfileRepository

RULES = ScoringRules(threshold=60, batch_limit=10)


class TitleScorer:
    """Scores 90 for Python jobs, 30 otherwise, and fails on 'Broken'."""

    def __init__(self) -> None:
        self.job_texts: list[str] = []

    def score(self, profile_text: str, job_text: str) -> FitScore:
        self.job_texts.append(job_text)
        if "Broken" in job_text:
            raise AiReplyError("bad reply")
        score = 90 if "Python" in job_text else 30
        return FitScore(score=score, reasons=[f"fit {score}"], missing_skills=["Go"])


def build() -> tuple[ScoringService, InboxService, TitleScorer]:
    profiles = ProfileService(InMemoryProfileRepository())
    profiles.save_profile(
        ProfileData(
            full_name="Ada",
            email="ada@example.com",
            skills=["python"],
            target_roles=["software engineer"],
        )
    )
    inbox = InboxService(InMemoryJobRepository())
    scorer = TitleScorer()
    return ScoringService(profiles, inbox, scorer), inbox, scorer


def test_only_relevant_jobs_reach_the_model_newest_first() -> None:
    service, inbox, scorer = build()
    inbox.add_job(NewJob(title="Waiter", company="Cafe"))
    inbox.add_job(NewJob(title="Software Engineer", company="Acme", description="python"))
    inbox.add_job(NewJob(title="Engineer", company="Beta"))

    report = service.score_new(RULES)

    assert report.unrelated_role == 1
    assert report.scored == 2
    assert "Company: Beta" in scorer.job_texts[0]


def test_scores_reasons_and_gaps_are_stored_on_the_job() -> None:
    service, inbox, _ = build()
    ad = "Python and Go services. " * 30
    job = inbox.add_job(NewJob(title="Python Software Engineer", company="Acme", description=ad))

    service.score_new(RULES)

    stored = inbox.get_job(job.id)
    assert (stored.fit_score, stored.fit_reasons) == (
        90,
        ["fit 90"],
    )
    assert stored.missing_skills == ["Go"]


def test_scores_below_the_threshold_are_counted_but_not_top_matches() -> None:
    service, inbox, _ = build()
    inbox.add_job(NewJob(title="Python Software Engineer", company="Acme"))
    inbox.add_job(NewJob(title="Software Engineer", company="Beta"))

    report = service.score_new(RULES)

    assert (report.qualified, report.below_threshold) == (1, 1)
    assert [job.company for job in service.qualified_jobs(60)] == ["Acme"]


def test_the_batch_limit_caps_model_calls() -> None:
    service, inbox, scorer = build()
    for number in range(5):
        inbox.add_job(NewJob(title=f"Software Engineer {number}", company="Acme"))

    service.score_new(ScoringRules(threshold=60, batch_limit=2))

    assert len(scorer.job_texts) == 2


def test_scored_jobs_are_not_scored_again() -> None:
    service, inbox, scorer = build()
    inbox.add_job(NewJob(title="Software Engineer", company="Acme"))

    service.score_new(RULES)
    service.score_new(RULES)

    assert len(scorer.job_texts) == 1


def test_a_bad_model_reply_fails_one_job_and_the_run_continues() -> None:
    service, inbox, _ = build()
    inbox.add_job(NewJob(title="Broken Software Engineer", company="Acme"))
    inbox.add_job(NewJob(title="Software Engineer", company="Beta"))

    report = service.score_new(RULES)

    assert (report.failed, report.scored) == (1, 1)


def test_excluded_jobs_are_never_scored() -> None:
    service, inbox, scorer = build()
    job = inbox.add_job(NewJob(title="Software Engineer", company="Acme", url="u"))
    inbox.mark_expired("u")

    with pytest.raises(JobExcludedError):
        service.score_job(job.id)
    assert service.score_new(RULES).scored == 0
    assert scorer.job_texts == []
