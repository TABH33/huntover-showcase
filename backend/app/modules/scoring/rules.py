from app.core.config import Settings
from app.modules.scoring.prefilter import RolePrefilter
from app.modules.scoring.schemas import ScoringRules


def build_scoring_rules(settings: Settings, batch_limit: int) -> ScoringRules:
    prefilter = RolePrefilter(
        title_keywords=settings.scoring_title_keywords,
        reject_keywords=settings.scoring_reject_keywords,
        home_places=settings.scoring_home_places,
        other_places=settings.scoring_other_places,
    )
    return ScoringRules(
        threshold=settings.fit_score_threshold,
        batch_limit=batch_limit,
        prefilter=prefilter,
        role_families=settings.scoring_role_families,
        unlisted_role_weight=settings.scoring_unlisted_role_weight,
        title_only_cap=settings.title_only_score_cap,
    )
