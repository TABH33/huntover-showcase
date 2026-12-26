from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse

from app.api.job_dependencies import provide_sync_job_service
from app.api.mail_dependencies import (
    provide_callback_connection_service,
    provide_connection_service,
    provide_mail_triage,
    provide_proposal_service,
    provide_redirect_base,
    provide_review_queue,
)
from app.modules.email_watcher import (
    AuthorizationLink,
    ConnectionService,
    MailTriage,
    ProposalService,
    ProposedApplication,
    ProviderStatus,
    ReviewItem,
    ReviewQueue,
)
from app.modules.scheduler import SyncJobService, SyncRunView
from app.modules.tracker import TrackedApplication

router = APIRouter(tags=["mail"])

CONNECTED_PAGE = "<h1>Connected</h1><p>You can close this tab and return to HuntOver.</p>"

ConnectionServiceDependency = Annotated[ConnectionService, Depends(provide_connection_service)]


@router.get("/mail/status")
def read_status(service: ConnectionServiceDependency) -> list[ProviderStatus]:
    return service.list_status()


@router.post("/mail/connect/{provider}")
def start_connection(
    provider: str,
    service: ConnectionServiceDependency,
    redirect_base: Annotated[str, Depends(provide_redirect_base)],
) -> AuthorizationLink:
    return service.start(provider, redirect_base)


@router.get("/mail/callback/{provider}", response_class=HTMLResponse)
def finish_connection(
    provider: str,
    request: Request,
    service: Annotated[ConnectionService, Depends(provide_callback_connection_service)],
) -> str:
    service.complete(provider, dict(request.query_params))
    return CONNECTED_PAGE


@router.post("/mail/sync", status_code=202)
def start_sync(
    service: Annotated[SyncJobService, Depends(provide_sync_job_service)],
    max_messages: Annotated[int | None, Query(ge=1, le=500)] = None,
) -> SyncRunView:
    return service.start(max_messages)


@router.get("/mail/sync/{run_id}")
def read_sync(
    run_id: str, service: Annotated[SyncJobService, Depends(provide_sync_job_service)]
) -> SyncRunView:
    return service.get(run_id)


# Must be included before the applications router, whose /{application_id} would capture "review".
@router.post("/applications/review/rematch")
def rematch_review(triage: Annotated[MailTriage, Depends(provide_mail_triage)]) -> dict[str, int]:
    return {"resolved": triage.rematch_review()}


@router.get("/applications/review")
def list_review(queue: Annotated[ReviewQueue, Depends(provide_review_queue)]) -> list[ReviewItem]:
    return queue.list_items()


@router.get("/applications/review/proposals")
def propose_applications(
    service: Annotated[ProposalService, Depends(provide_proposal_service)],
) -> list[ProposedApplication]:
    return service.propose()


@router.post("/applications/review/proposals/accept", status_code=201)
def accept_proposals(
    service: Annotated[ProposalService, Depends(provide_proposal_service)],
) -> list[TrackedApplication]:
    return service.accept_all()
