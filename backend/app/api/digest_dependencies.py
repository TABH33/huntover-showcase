from typing import Annotated

from fastapi import Depends

from app.api.action_dependencies import provide_action_center_service
from app.api.ai_dependencies import provide_usage_guard
from app.api.dependencies import (
    provide_applied_service,
    provide_scoring_service,
    provide_tracker_service,
)
from app.core.config import load_settings
from app.modules.action_center import ActionCenterService
from app.modules.ai import UsageGuard
from app.modules.applied import AppliedJobsService
from app.modules.digest import (
    DailyTargetRules,
    DigestRules,
    DigestService,
    DigestSources,
    JobSources,
)
from app.modules.scoring import ScoringService
from app.modules.tracker import TrackerService

DIGEST_WINDOW_DAYS = 1
DIGEST_TOP_LIMIT = 5


def provide_digest_sources(
    actions: Annotated[ActionCenterService, Depends(provide_action_center_service)],
    tracker: Annotated[TrackerService, Depends(provide_tracker_service)],
    usage: Annotated[UsageGuard, Depends(provide_usage_guard)],
) -> DigestSources:
    return DigestSources(actions, tracker, usage)


def provide_digest_jobs(
    scoring: Annotated[ScoringService, Depends(provide_scoring_service)],
    applied: Annotated[AppliedJobsService, Depends(provide_applied_service)],
) -> JobSources:
    return JobSources(scoring, applied)


def provide_digest_service(
    sources: Annotated[DigestSources, Depends(provide_digest_sources)],
    jobs: Annotated[JobSources, Depends(provide_digest_jobs)],
) -> DigestService:
    settings = load_settings()
    target = DailyTargetRules(
        settings.daily_application_target,
        settings.autopilot_min_fit_score,
        settings.scheduler_timezone,
    )
    rules = DigestRules(settings.fit_score_threshold, DIGEST_WINDOW_DAYS, DIGEST_TOP_LIMIT, target)
    return DigestService(sources, jobs, rules)
