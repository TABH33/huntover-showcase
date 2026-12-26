from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import (
    action_center,
    analytics,
    answers,
    applications,
    assist,
    autopilot,
    digest,
    discovery,
    follow_ups,
    health,
    jobs,
    mail,
    outbox,
    pipeline,
    profile,
    resolver,
    screeners,
    tasks,
    usage,
    watchlist,
)
from app.core.errors import (
    AiReplyError,
    AiUnavailableError,
    ApplicationMovedOnError,
    CvImportError,
    DuplicateJobError,
    HuntOverError,
    JobAdTooThinError,
    JobExcludedError,
    LetterTextDeletedError,
    MailAccessError,
    MailSetupError,
    NotFoundError,
    SecretError,
    TrainingProgramError,
)
from app.db.migrations import upgrade_to_latest
from app.db.session import engine
from app.jobs import start_background_jobs, stop_background_jobs

STATUS_CODE_BY_ERROR: dict[type[HuntOverError], int] = {
    NotFoundError: 404,
    DuplicateJobError: 409,
    ApplicationMovedOnError: 409,
    TrainingProgramError: 409,
    JobExcludedError: 409,
    JobAdTooThinError: 422,
    CvImportError: 422,
    LetterTextDeletedError: 410,
    AiReplyError: 502,
    AiUnavailableError: 503,
    MailSetupError: 409,
    MailAccessError: 502,
    SecretError: 503,
}


@asynccontextmanager
async def prepare_database(_: FastAPI) -> AsyncIterator[None]:
    upgrade_to_latest(engine)
    start_background_jobs()
    yield
    stop_background_jobs()


def describe_error(_: Request, error: HuntOverError) -> JSONResponse:
    return JSONResponse(status_code=find_status_code(error), content={"detail": str(error)})


def find_status_code(error: HuntOverError) -> int:
    for error_type, status_code in STATUS_CODE_BY_ERROR.items():
        if isinstance(error, error_type):
            return status_code
    return 500


app = FastAPI(title="HuntOver", lifespan=prepare_database)
for router_module in (
    health,
    profile,
    mail,
    applications,
    autopilot,
    jobs,
    action_center,
    analytics,
    answers,
    assist,
    follow_ups,
    digest,
    usage,
    watchlist,
    pipeline,
    resolver,
    outbox,
    discovery,
    screeners,
    tasks,
):
    app.include_router(router_module.router)
for error_type in STATUS_CODE_BY_ERROR:
    app.add_exception_handler(error_type, describe_error)
