from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.job_dependencies import provide_background_tasks
from app.modules.background import BackgroundTask

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("")
def list_tasks(
    tasks: Annotated[list[BackgroundTask], Depends(provide_background_tasks)],
) -> list[BackgroundTask]:
    return tasks
