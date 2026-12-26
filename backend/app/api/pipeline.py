from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.job_dependencies import provide_pipeline_launcher, provide_pipeline_status
from app.modules.pipeline import PipelineLauncher, PipelineStatus

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


@router.get("")
def read_pipeline(
    status: Annotated[PipelineStatus, Depends(provide_pipeline_status)],
) -> PipelineStatus:
    return status


@router.post("/run", status_code=202)
def run_pipeline(
    launcher: Annotated[PipelineLauncher, Depends(provide_pipeline_launcher)],
) -> JSONResponse:
    started = launcher.launch()
    return JSONResponse({"started": started}, status_code=202 if started else 409)


@router.post("/score-backlog", status_code=202)
def score_backlog(
    launcher: Annotated[PipelineLauncher, Depends(provide_pipeline_launcher)],
) -> JSONResponse:
    started = launcher.launch_backlog()
    return JSONResponse({"started": started}, status_code=202 if started else 409)
