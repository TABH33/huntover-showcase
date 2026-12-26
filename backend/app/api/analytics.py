from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends

from app.api.dependencies import provide_inbox_service, provide_tracker_service
from app.api.identity import CurrentUserId, SessionDependency
from app.core.config import load_settings
from app.modules.analytics import (
    AnalyticsOverview,
    AnalyticsRules,
    AnalyticsService,
    AnalyticsSources,
    TodayStats,
)
from app.modules.emailing import EmailKind, OutboundStatus, SqlOutboxRepository
from app.modules.inbox import InboxService
from app.modules.tracker import TrackerService

router = APIRouter(prefix="/analytics", tags=["analytics"])

RangeName = Literal["7d", "30d", "all"]


def provide_emailed_job_ids(
    session: SessionDependency, user_id: CurrentUserId
) -> Callable[[], frozenset[int]]:
    outbox = SqlOutboxRepository(session, user_id)

    def emailed_job_ids() -> frozenset[int]:
        sent = [item for item in outbox.list_all() if item.status == OutboundStatus.SENT]
        applications = (EmailKind.APPLICATION, EmailKind.SPECULATIVE)
        return frozenset(
            item.job_id for item in sent if item.kind in applications and item.job_id is not None
        )

    return emailed_job_ids


def provide_analytics_service(
    tracker: Annotated[TrackerService, Depends(provide_tracker_service)],
    inbox: Annotated[InboxService, Depends(provide_inbox_service)],
    emailed: Annotated[Callable[[], frozenset[int]], Depends(provide_emailed_job_ids)],
) -> AnalyticsService:
    settings = load_settings()
    rules = AnalyticsRules(
        settings.scheduler_timezone,
        settings.daily_application_target,
        settings.daily_pipeline_hour,
    )
    return AnalyticsService(AnalyticsSources(tracker, inbox, emailed), rules)


AnalyticsDependency = Annotated[AnalyticsService, Depends(provide_analytics_service)]


@router.get("/today")
def read_today(service: AnalyticsDependency) -> TodayStats:
    return service.today()


@router.get("/overview")
def read_overview(service: AnalyticsDependency, range: RangeName = "30d") -> AnalyticsOverview:  # noqa: A002
    return service.overview(range)
