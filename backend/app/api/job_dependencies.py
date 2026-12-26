from typing import Annotated

from fastapi import Depends

from app.api.identity import CurrentUserId, SessionDependency
from app.jobs import (
    BackgroundCvLauncher,
    BackgroundLauncher,
    BackgroundPipelineLauncher,
    BackgroundRescoreLauncher,
    pipeline_board,
    task_board,
)
from app.modules.background import BackgroundTask
from app.modules.pipeline import PipelineLauncher, PipelineStatus
from app.modules.profile import CvLauncher
from app.modules.rescore import RescoreLauncher
from app.modules.scheduler import RunLauncher, SqlSyncRunStore, SyncJobService


def provide_run_launcher(user_id: CurrentUserId) -> RunLauncher:
    return BackgroundLauncher(user_id)


def provide_sync_job_service(
    session: SessionDependency,
    user_id: CurrentUserId,
    launcher: Annotated[RunLauncher, Depends(provide_run_launcher)],
) -> SyncJobService:
    return SyncJobService(SqlSyncRunStore(session, user_id), launcher)


def provide_pipeline_launcher(user_id: CurrentUserId) -> PipelineLauncher:
    return BackgroundPipelineLauncher(user_id)


def provide_pipeline_status(user_id: CurrentUserId) -> PipelineStatus:
    return pipeline_board.read(user_id)


def provide_cv_launcher(user_id: CurrentUserId) -> CvLauncher:
    return BackgroundCvLauncher(user_id)


def provide_background_tasks(user_id: CurrentUserId) -> list[BackgroundTask]:
    return task_board.list(user_id)


def provide_rescore_launcher(user_id: CurrentUserId) -> RescoreLauncher:
    return BackgroundRescoreLauncher(user_id)
