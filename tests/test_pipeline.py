import json

from fastapi.testclient import TestClient

from app.adapters.company_research import AiCompanyResearcher
from app.adapters.fit_scoring import AiFitScorer
from app.api.job_dependencies import provide_pipeline_launcher
from app.db.models import ProfileData
from app.main import app
from app.modules.applied import AppliedJobsService, AppliedRules
from app.modules.inbox import InboxService, NewJob
from app.modules.pipeline import (
    PauseCheck,
    PipelineRules,
    PipelineService,
    PipelineState,
    PipelineStatusBoard,
    PipelineSteps,
    never_paused,
)
from app.modules.profile import ProfileService
from app.modules.research import ResearchService, ResearchSources
from app.modules.resolver import NoResolver, ResolverReport
from app.modules.scoring import ScoringRules, ScoringService
from app.modules.tracker import TrackerService
from app.modules.watchlist import WatchlistService
from fakes import (
    FakeTaskAi,
    FakeWebReader,
    InMemoryApplicationRepository,
    InMemoryJobRepository,
    InMemoryProfileRepository,
    InMemoryResearchCache,
)

SCORE = json.dumps({"score": 80, "reasons": ["fits"], "missing_skills": []})
RESEARCH = json.dumps(
    {
        "summary": "Makes games",
        "product": "Game",
        "tech_stack": [],
        "recent_news": [],
        "hiring_manager": "unknown",
    }
)


class RoutingAi(FakeTaskAi):
    """Answers scoring prompts with a score and research prompts with a company summary."""

    def __init__(self) -> None:
        super().__init__("{}")

    def complete(self, request) -> str:
        self.requests.append(request)
        return SCORE if "rate how well" in request.instructions else RESEARCH


def build(
    with_profile: bool = True,
    resolver: object | None = None,
    is_paused: PauseCheck = never_paused,
) -> tuple[PipelineService, InboxService, InMemoryJobRepository]:
    repository = InMemoryJobRepository()
    inbox = InboxService(repository)
    profiles = ProfileService(InMemoryProfileRepository())
    if with_profile:
        profiles.save_profile(
            ProfileData(full_name="Ada", email="a@example.com", target_roles=["engineer"])
        )
    ai = RoutingAi()
    sources = ResearchSources(FakeWebReader(), InMemoryResearchCache(), cache_days=30)
    steps = PipelineSteps(
        watchlist=WatchlistService(_NoWatchlist(), [], inbox),
        inbox=inbox,
        scoring=ScoringService(profiles, inbox, AiFitScorer(ai)),
        research=ResearchService(inbox, AiCompanyResearcher(ai), sources),
        applied=AppliedJobsService(
            TrackerService(InMemoryApplicationRepository()), AppliedRules(30)
        ),
        resolver=resolver or NoResolver(),
    )
    rules = PipelineRules(
        ScoringRules(threshold=60, batch_limit=10), research_limit=5, backlog_limit=100
    )
    return PipelineService(steps, rules, is_paused), inbox, repository


class _NoWatchlist:
    def list_all(self) -> list:
        return []


def test_the_run_cleans_scores_and_researches_the_best_matches() -> None:
    service, inbox, repository = build()
    ad = "Software engineering with Python. " * 20
    inbox.add_job(NewJob(title="Software Engineer", company="Acme", description=ad))
    repository.create(
        NewJob(title="Software Engineer", company="Acme Pty Ltd", url="https://x", description=ad)
    )
    inbox.add_job(NewJob(title="Waiter", company="Cafe"))
    steps: list[str] = []

    report = service.run(lambda step, _: steps.append(step))

    assert report.cleaning.duplicates == 1
    assert (report.scoring.scored, report.scoring.qualified) == (1, 1)
    assert report.scoring.unrelated_role == 1
    assert report.researched == 1
    assert steps == [
        "fetching job boards",
        "cleaning the inbox",
        "looking for full ads on employer sites",
        "scoring jobs",
        "writing title-based letters",
        "researching top matches",
    ]


def test_a_paused_run_stops_before_scoring_and_says_so() -> None:
    service, inbox, _ = build(is_paused=lambda: True)
    inbox.add_job(NewJob(title="Software Engineer", company="Acme", description="Python. " * 50))
    steps: list[str] = []

    report = service.run(lambda step, _: steps.append(step))

    assert report.scoring.scored == 0
    assert steps == ["fetching job boards", "cleaning the inbox"]
    assert "paused" in report.problems[0]


def test_pausing_during_a_run_stops_it_at_the_next_step() -> None:
    answers = iter([False, True])
    service, inbox, _ = build(is_paused=lambda: next(answers, True))
    inbox.add_job(NewJob(title="Software Engineer", company="Acme", description="Python. " * 50))
    steps: list[str] = []

    report = service.run(lambda step, _: steps.append(step))

    assert steps[-1] == "looking for full ads on employer sites"
    assert report.researched == 0


def test_without_a_profile_the_run_still_cleans_and_says_what_is_missing() -> None:
    service, inbox, _ = build(with_profile=False)
    inbox.add_job(NewJob(title="Engineer", company="Acme"))

    report = service.run()

    assert report.scoring.scored == 0
    assert "import a CV" in report.problems[0]


def test_one_run_per_user_at_a_time() -> None:
    board = PipelineStatusBoard()

    assert board.try_start(1) is True
    assert board.try_start(1) is False
    board.finish(1, board.read(1).report)
    assert board.read(1).state == PipelineState.DONE
    assert board.try_start(1) is True
    assert board.try_start(2) is True


def test_the_pipeline_endpoints_start_and_report(client: TestClient) -> None:
    class Launcher:
        def launch(self) -> bool:
            return True

        def launch_backlog(self) -> bool:
            return True

    app.dependency_overrides[provide_pipeline_launcher] = Launcher

    assert client.post("/pipeline/run").status_code == 202
    assert client.post("/pipeline/score-backlog").status_code == 202
    assert client.get("/pipeline").json()["state"] == "idle"


def test_the_run_looks_for_employer_ads_before_scoring_and_rescoring_resolved_jobs() -> None:
    class FakeResolver:
        def __init__(self) -> None:
            self.calls = 0

        def resolve_all(self, jobs):
            self.calls += 1
            return ResolverReport(checked=1, full_ads=1)

    resolver = FakeResolver()
    steps_taken: list[str] = []
    service, _, _ = build(resolver=resolver)

    report = service.run(lambda step, _: steps_taken.append(step))

    assert resolver.calls == 1
    assert report.resolver.full_ads == 1
    assert steps_taken.index("looking for full ads on employer sites") < steps_taken.index(
        "scoring jobs"
    )
