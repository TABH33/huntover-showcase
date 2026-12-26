import re
from dataclasses import dataclass

from app.core.job_text import is_stub_ad
from app.core.required_stack import StackVerdict, judge_required_stack
from app.core.role_families import RoleFamily
from app.core.seniority import judge_seniority
from app.modules.inbox import JobRecord
from app.modules.scoring.prefilter import KEEP
from app.modules.scoring.schemas import ScoringRules

ADJUSTMENT_PREFIX = "Score adjusted:"
STALE_PREFIXES = (ADJUSTMENT_PREFIX, "Seniority:")
UNLISTED_ROLE_NAME = "other IT role"


@dataclass(frozen=True)
class Adjusted:
    score: int
    notes: list[str]


def adjust_fit(job: JobRecord, model_score: int, rules: ScoringRules) -> Adjusted:
    """The model's score, changed only by deterministic rules; safe to repeat on stored scores."""
    if rules.prefilter.drop_reason(job) != KEEP:
        return Adjusted(0, ["unrelated role or place, filtered out"])
    weighted = _weighted(job, model_score, rules)
    score, notes = weighted.score, list(weighted.notes)
    verdict = judge_seniority(job.title, job.description)
    if score > verdict.ceiling:
        score = verdict.ceiling
        notes.append(verdict.explanation())
    stack = _stack_verdict(job, rules)
    if stack is not None and score > stack.cap:
        score = stack.cap
        notes.append(stack.note)
    if is_stub_ad(job.description) and score > rules.title_only_cap:
        score = rules.title_only_cap
        notes.append(f"title and company only, capped at {score} until the ad is pasted")
    return Adjusted(score, notes)


def _stack_verdict(job: JobRecord, rules: ScoringRules) -> StackVerdict | None:
    if not rules.candidate_stack_text or is_stub_ad(job.description):
        return None
    return judge_required_stack(job.description, rules.candidate_stack_text)


def with_adjustments(reasons: list[str], adjusted: Adjusted) -> list[str]:
    kept = [reason for reason in reasons if not reason.startswith(STALE_PREFIXES)]
    return [*kept, *(f"{ADJUSTMENT_PREFIX} {note}" for note in adjusted.notes)]


def match_family(title: str, families: list[RoleFamily]) -> RoleFamily | None:
    spaced = re.sub(r"[-_/|,()]+", " ", title.lower())
    for family in families:
        pattern = "|".join(re.escape(word) for word in family.keywords)
        if re.search(rf"\b(?:{pattern})\b", spaced):
            return family
    return None


def _weighted(job: JobRecord, score: int, rules: ScoringRules) -> Adjusted:
    family = match_family(job.title, rules.role_families)
    name = family.name if family else UNLISTED_ROLE_NAME
    weight = family.weight if family else rules.unlisted_role_weight
    if weight >= 1:
        return Adjusted(score, [])
    return Adjusted(round(score * weight), [f"{name} counts x{weight}"])
