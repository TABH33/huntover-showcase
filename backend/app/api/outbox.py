from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.identity import CurrentUserId, SessionDependency
from app.jobs import build_email_service
from app.modules.emailing import (
    AuditEntry,
    EmailApplicationService,
    EmailEdit,
    OutboundRecord,
    OutboxSummary,
)

router = APIRouter(prefix="/outbox", tags=["outbox"])


def provide_email_service(
    session: SessionDependency, user_id: CurrentUserId
) -> EmailApplicationService:
    return build_email_service(session, user_id)


EmailDependency = Annotated[EmailApplicationService, Depends(provide_email_service)]


@router.get("")
def list_outbox(service: EmailDependency) -> list[OutboundRecord]:
    return service.list_outbox()


@router.get("/summary")
def read_summary(service: EmailDependency) -> OutboxSummary:
    return service.summarize()


@router.post("/{outbound_id}/approve")
def approve(outbound_id: int, service: EmailDependency) -> OutboundRecord:
    return service.approve(outbound_id)


@router.put("/{outbound_id}")
def edit(outbound_id: int, change: EmailEdit, service: EmailDependency) -> OutboundRecord:
    return service.edit(outbound_id, change.body)


@router.post("/{outbound_id}/cancel")
def cancel(outbound_id: int, service: EmailDependency) -> OutboundRecord:
    return service.cancel(outbound_id)


@router.get("/{outbound_id}/audit")
def read_audit(outbound_id: int, service: EmailDependency) -> list[AuditEntry]:
    return service.read_audit(outbound_id)
