from sqlmodel import SQLModel

from app.core.role_families import DEFAULT_ROLE_FAMILIES, UNLISTED_ROLE_WEIGHT, RoleFamily
from app.modules.scoring.prefilter import RolePrefilter


class ScoringRules(SQLModel):
    threshold: int
    batch_limit: int
    skip_job_ids: list[int] = []
    prefilter: RolePrefilter = RolePrefilter()
    role_families: list[RoleFamily] = DEFAULT_ROLE_FAMILIES
    unlisted_role_weight: float = UNLISTED_ROLE_WEIGHT
    title_only_cap: int = 70
    candidate_stack_text: str = ""


class ScoringReport(SQLModel):
    scored: int = 0
    qualified: int = 0
    below_threshold: int = 0
    not_relevant: int = 0
    unrelated_role: int = 0
    wrong_location: int = 0
    already_applied: int = 0
    capped_by_seniority: int = 0
    scored_on_title_only: int = 0
    failed: int = 0
    stopped_early: bool = False
    problems: list[str] = []
