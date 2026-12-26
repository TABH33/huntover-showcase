from dataclasses import dataclass

from app.adapters.fit_scoring import FitScorer
from app.core.ad_excerpt import excerpt_for_scoring
from app.core.descriptions import describe_profile
from app.core.errors import (
    AiReplyError,
    AiUnavailableError,
    JobExcludedError,
    TrainingProgramError,
)
from app.core.job_text import is_stub_ad
from app.core.seniority import judge_seniority
from app.core.training_programs import is_training_program
from app.db.models import ProfileData
from app.modules.inbox import FitDetails, InboxService, JobRecord
from app.modules.profile import ProfileService
from app.modules.scoring.adjustment import adjust_fit, with_adjustments
from app.modules.scoring.prefilter import UNRELATED_ROLE, WRONG_LOCATION
from app.modules.scoring.relevance import profile_terms, relevance
from app.modules.scoring.schemas import ScoringReport, ScoringRules

CONSECUTIVE_FAILURE_LIMIT = 5
DEFAULT_RULES = ScoringRules(threshold=60, batch_limit=1)


@dataclass
class ScoringRun:
    profile: ProfileData
    rules: ScoringRules
    report: ScoringReport
    model_calls: int = 0
    failures_in_a_row: int = 0

    @property
    def has_budget(self) -> bool:
        return self.model_calls < self.rules.batch_limit

    @property
    def is_failing(self) -> bool:
        return self.failures_in_a_row >= CONSECUTIVE_FAILURE_LIMIT


class ScoringService:
    def __init__(self, profiles: ProfileService, inbox: InboxService, scorer: FitScorer) -> None:
        self._profiles = profiles
        self._inbox = inbox
        self._scorer = scorer

    def score_job(self, job_id: int, rules: ScoringRules = DEFAULT_RULES) -> FitDetails:
        job = self._inbox.get_job(job_id)
        if job.excluded:
            raise JobExcludedError(job.id, job.excluded_reason)
        if is_training_program(job.title, job.company):
            raise TrainingProgramError(job.title)
        profile = self._profiles.get_profile()
        return self._score(job, profile, with_profile_stack(rules, profile))

    def score_new(self, rules: ScoringRules) -> ScoringReport:
        profile = self._profiles.get_profile()
        run = ScoringRun(profile, with_profile_stack(rules, profile), ScoringReport())
        for job in self._pick_candidates(run):
            if run.is_failing:
                run.report.stopped_early = True
                break
            if not run.has_budget:
                break
            self._score_or_cap(job, run)
        return run.report

    def waiting_jobs(self) -> list[JobRecord]:
        return [job for job in self._inbox.list_jobs() if job.fit_score is None]

    def qualified_jobs(self, threshold: int) -> list[JobRecord]:
        return sorted(self._inbox.list_scored_jobs(threshold), key=_ranking_key)

    def rerank(self, rules: ScoringRules) -> int:
        """Re-applies the deterministic rules to the stored model scores; no model calls."""
        changed = 0
        rules = with_profile_stack(rules, self._profiles.get_profile())
        for job in self._inbox.list_jobs():
            if job.fit_score is None:
                continue
            model_score = job.fit_score if job.model_score is None else job.model_score
            adjusted = adjust_fit(job, model_score, rules)
            details = FitDetails(
                score=adjusted.score,
                reasons=with_adjustments(job.fit_reasons, adjusted),
                missing_skills=job.missing_skills,
                model_score=model_score,
            )
            if (details.score, details.reasons) != (job.fit_score, job.fit_reasons):
                self._inbox.record_fit(job.id, details)
                changed += 1
        return changed

    def _pick_candidates(self, run: ScoringRun) -> list[JobRecord]:
        wanted = self._drop_unwanted(self.waiting_jobs(), run)
        terms = profile_terms(run.profile)
        # A stub ad has too little text to judge, so only full ads are checked for overlap.
        relevant = [job for job in wanted if is_stub_ad(job.description) or relevance(job, terms)]
        run.report.not_relevant = len(wanted) - len(relevant)
        # Discovery order is the best "newest" signal: most alert jobs carry no posting date.
        return sorted(relevant, key=lambda job: job.id, reverse=True)

    def _drop_unwanted(self, waiting: list[JobRecord], run: ScoringRun) -> list[JobRecord]:
        already_applied = set(run.rules.skip_job_ids)
        wanted = []
        for job in waiting:
            if job.id in already_applied:
                run.report.already_applied += 1
                continue
            reason = run.rules.prefilter.drop_reason(job)
            if reason == UNRELATED_ROLE:
                run.report.unrelated_role += 1
            elif reason == WRONG_LOCATION:
                run.report.wrong_location += 1
            else:
                wanted.append(job)
        return wanted

    def _score_or_cap(self, job: JobRecord, run: ScoringRun) -> None:
        verdict = judge_seniority(job.title, job.description)
        if verdict.ceiling < run.rules.threshold:
            adjusted = adjust_fit(job, verdict.ceiling, run.rules)
            capped = FitDetails(
                score=adjusted.score,
                reasons=with_adjustments([], adjusted),
                missing_skills=[],
                model_score=verdict.ceiling,
            )
            self._inbox.record_fit(job.id, capped)
            run.report.capped_by_seniority += 1
            return
        run.model_calls += 1
        self._score_and_count(job, run)

    def _score_and_count(self, job: JobRecord, run: ScoringRun) -> None:
        try:
            details = self._score(job, run.profile, run.rules)
        except (AiReplyError, AiUnavailableError) as error:
            run.failures_in_a_row += 1
            run.report.failed += 1
            run.report.problems.append(f"job {job.id}: {error}")
            return
        run.failures_in_a_row = 0
        run.report.scored += 1
        self._note_stub_ad(job, run)
        if details.score >= run.rules.threshold:
            run.report.qualified += 1
        else:
            run.report.below_threshold += 1

    def _note_stub_ad(self, job: JobRecord, run: ScoringRun) -> None:
        if is_stub_ad(job.description):
            self._inbox.flag_thin_ad(job.id)
            run.report.scored_on_title_only += 1

    def _score(self, job: JobRecord, profile: ProfileData, rules: ScoringRules) -> FitDetails:
        fit = self._scorer.score(describe_profile(profile), excerpt_for_scoring(job.as_text()))
        adjusted = adjust_fit(job, fit.score, rules)
        details = FitDetails(
            score=adjusted.score,
            reasons=with_adjustments(fit.reasons, adjusted),
            missing_skills=fit.missing_skills,
            model_score=fit.score,
        )
        self._inbox.record_fit(job.id, details)
        return details


def with_profile_stack(rules: ScoringRules, profile: ProfileData) -> ScoringRules:
    stack_text = " ".join([*profile.skills, profile.summary])
    return rules.model_copy(update={"candidate_stack_text": stack_text})


def _ranking_key(job: JobRecord) -> tuple[int, bool, int]:
    """Higher score first, then full ads before title-only ones, then the model's own score."""
    return (-job.fit_score, is_stub_ad(job.description), -(job.model_score or 0))
