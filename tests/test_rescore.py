from datetime import UTC, datetime

from app.adapters.fit_scoring import FitScore
from app.core.errors import AiUnavailableError
from app.db.models import ApplicationStatus, ProfileData
from app.modules.applied import AppliedJobsService, AppliedRules
from app.modules.inbox import FitDetails, InboxService, NewJob
from app.modules.profile import ProfileService
from app.modules.reports.format import describe_rescore
from app.modules.reports.schemas import ReportFacts
from app.modules.rescore import RescoreParts, RescoreService
from app.modules.rescore.schemas import RescoreRunRecord, ScoreMove
from app.modules.scoring import ScoringRules, ScoringService
from app.modules.tracker import NewApplication, TrackerService
from fakes import InMemoryApplicationRepository, InMemoryJobRepository, InMemoryProfileRepository
from test_daily_report import make_digest

NOW = datetime(2026, 12, 25, tzinfo=UTC)
FULL_AD = "Write and test programs in Python every day. " * 20
RULES = ScoringRules(threshold=60, batch_limit=0)


class ScriptedScorer:
    def __init__(self, scores: dict[str, int | Exception]) -> None:
        self._scores = scores

    def score(self, profile_text: str, job_text: str) -> FitScore:
        outcome = next(value for title, value in self._scores.items() if title in job_text)
        if isinstance(outcome, Exception):
            raise outcome
        return FitScore(score=outcome, reasons=["Matches"], missing_skills=[])


class InMemoryRescoreRepository:
    def __init__(self) -> None:
        self.runs: list[RescoreRunRecord] = []

    def start(self, total: int) -> RescoreRunRecord:
        run = RescoreRunRecord(
            id=len(self.runs) + 1,
            total=total,
            failed=0,
            moves=[],
            started_at=NOW,
            finished_at=None,
            reported_at=None,
        )
        self.runs.append(run)
        return run

    def find_unfinished(self):
        return next((run for run in self.runs if run.finished_at is None), None)

    def add_move(self, run_id: int, move: ScoreMove) -> None:
        self._get(run_id).moves.append(move)

    def add_failure(self, run_id: int) -> None:
        self._get(run_id).failed += 1

    def finish(self, run_id: int) -> None:
        self._get(run_id).finished_at = NOW

    def find_unreported(self):
        return next((run for run in self.runs if run.finished_at and not run.reported_at), None)

    def mark_reported(self, run_id: int) -> None:
        self._get(run_id).reported_at = NOW

    def _get(self, run_id: int) -> RescoreRunRecord:
        return next(run for run in self.runs if run.id == run_id)


class Rig:
    def __init__(self, scores: dict[str, int | Exception]) -> None:
        profiles = ProfileService(InMemoryProfileRepository())
        profiles.save_profile(
            ProfileData(full_name="Ada", email="a@example.com", skills=["python"])
        )
        self.inbox = InboxService(InMemoryJobRepository())
        self.tracker = TrackerService(InMemoryApplicationRepository())
        self.repository = InMemoryRescoreRepository()
        parts = RescoreParts(
            scoring=ScoringService(profiles, self.inbox, ScriptedScorer(scores)),
            inbox=self.inbox,
            applied=AppliedJobsService(self.tracker, AppliedRules(30), lambda: NOW),
            repository=self.repository,
        )
        self.service = RescoreService(parts, RULES)

    def job(self, title: str, score: int, company: str = "Acme") -> int:
        listing = NewJob(title=title, company=company, description=FULL_AD)
        job = self.inbox.add_job(listing)
        self.inbox.record_fit(job.id, FitDetails(score=score, reasons=[], missing_skills=[]))
        return job.id


def test_every_open_job_at_or_above_the_minimum_is_scored_again() -> None:
    rig = Rig({"Alpha": 90, "Beta": 40, "Gamma": 55})
    alpha, beta, gamma = (
        rig.job("Python Developer Alpha", 70),
        rig.job("Python Developer Beta", 60),
        rig.job("Python Developer Gamma", 45),
    )

    run = rig.service.run(50)

    assert {move.job_id for move in rig.repository.runs[0].moves} == {alpha, beta}
    assert rig.inbox.get_job(alpha).fit_score == 90
    assert rig.inbox.get_job(gamma).fit_score == 45
    assert run.total == 2


def test_applied_jobs_are_not_scored_again() -> None:
    rig = Rig({"Alpha": 90, "Beta": 40})
    rig.job("Python Developer Alpha", 70, "Acme")
    beta = rig.job("Python Developer Beta", 60, "Zeta")
    rig.tracker.record_application(
        NewApplication(
            job_id=beta,
            title="Python Developer Beta",
            company="Zeta",
            status=ApplicationStatus.WITHDRAWN,
        )
    )

    rig.service.run(50)

    assert [move.title for move in rig.repository.runs[0].moves] == ["Python Developer Alpha"]


def test_a_finished_run_is_summarised_with_the_biggest_risers_and_fallers() -> None:
    rig = Rig({"Alpha": 95, "Beta": 50, "Gamma": 65})
    rig.job("Python Developer Alpha", 70, "A")
    rig.job("Python Developer Beta", 80, "B")
    rig.job("Python Developer Gamma", 65, "C")
    rig.service.run(50)

    summary = rig.service.summarize_unreported()

    assert [(move.title, move.change) for move in summary.risers] == [
        ("Python Developer Alpha", 25)
    ]
    assert [(move.title, move.change) for move in summary.fallers] == [
        ("Python Developer Beta", -30)
    ]
    assert [job.title for job in summary.top_jobs] == [
        "Python Developer Alpha",
        "Python Developer Gamma",
        "Python Developer Beta",
    ]


def test_a_run_is_reported_once() -> None:
    rig = Rig({"Alpha": 90})
    rig.job("Python Developer Alpha", 70)
    rig.service.run(50)
    summary = rig.service.summarize_unreported()

    rig.service.mark_reported(summary.run_id)

    assert rig.service.summarize_unreported() is None


def test_a_run_that_stops_on_repeated_failures_resumes_where_it_left_off() -> None:
    failing = AiUnavailableError("model is down")
    scores: dict[str, int | Exception] = {f"Job{n}": failing for n in range(1, 7)}
    scores["Job0"] = 80
    rig = Rig(scores)
    rig.job("Job0", 90)
    for number in range(1, 7):
        rig.job(f"Job{number}", 70)
    rig.service.run(50)
    assert rig.service.summarize_unreported() is None

    scores.update({f"Job{n}": 75 for n in range(1, 7)})
    rig.service.run(50)

    summary = rig.service.summarize_unreported()
    assert summary.rescored == 7 and summary.failed == 5


def test_the_daily_report_lists_the_movers_and_the_new_top_ten() -> None:
    rig = Rig({"Alpha": 95, "Beta": 50})
    rig.job("Python Developer Alpha", 70, "A")
    rig.job("Python Developer Beta", 80, "B")
    rig.service.run(50)
    facts = ReportFacts(make_digest(), 0, rescore=rig.service.summarize_unreported())

    text = "\n".join(describe_rescore(facts))

    assert "Biggest rises" in text and "70 to 95 (+25)  Python Developer Alpha, A" in text
    assert "Biggest falls" in text and "80 to 50 (-30)  Python Developer Beta, B" in text
    assert "New top 10:" in text and "95  Python Developer Alpha, A" in text


def test_the_report_has_no_re_score_section_when_nothing_finished() -> None:
    assert describe_rescore(ReportFacts(make_digest(), 0)) == []


def test_a_job_applied_to_after_the_run_is_left_out_of_the_report() -> None:
    rig = Rig({"Python Developer Alpha": 95, "Python Developer Beta": 50})
    rig.job("Python Developer Alpha", 70, "A")
    beta = rig.job("Python Developer Beta", 80, "B")
    rig.service.run(50)
    rig.tracker.record_application(
        NewApplication(
            job_id=beta,
            title="Python Developer Beta",
            company="B",
            status=ApplicationStatus.APPLIED,
        )
    )

    summary = rig.service.summarize_unreported()

    assert summary.fallers == []
    assert [job.company for job in summary.top_jobs] == ["A"]


def test_a_job_whose_ad_has_closed_is_left_out_of_the_report() -> None:
    rig = Rig({"Python Developer Alpha": 95})
    closed = rig.inbox.add_job(
        NewJob(
            title="Python Developer Alpha",
            company="A",
            description=FULL_AD + " Applications close on 10 December 2026.",
        )
    )
    rig.inbox.record_fit(closed.id, FitDetails(score=70, reasons=[], missing_skills=[]))
    rig.service.run(50)
    rig.repository.runs[0].moves.append(
        ScoreMove(job_id=closed.id, title="x", company="A", before=70, after=95)
    )

    summary = rig.service.summarize_unreported()

    assert summary.risers == [] and summary.top_jobs == []
