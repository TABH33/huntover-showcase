from typing import Annotated

from fastapi import APIRouter, Depends
from starlette.responses import Response

from app.api.dependencies import provide_follow_up_service
from app.modules.followups import FollowUp, FollowUpEdit, FollowUpReport, FollowUpService

router = APIRouter(prefix="/follow-ups", tags=["follow-ups"])

FollowUpServiceDependency = Annotated[FollowUpService, Depends(provide_follow_up_service)]


@router.get("")
def list_follow_ups(service: FollowUpServiceDependency) -> list[FollowUp]:
    return service.list_drafts()


@router.post("/draft-due")
def draft_due_follow_ups(service: FollowUpServiceDependency) -> FollowUpReport:
    return service.draft_due()


@router.patch("/{follow_up_id}")
def edit_follow_up(
    follow_up_id: int, edit: FollowUpEdit, service: FollowUpServiceDependency
) -> FollowUp:
    return service.edit_text(follow_up_id, edit.text)


@router.post("/{follow_up_id}/sent", status_code=204)
def mark_follow_up_sent(follow_up_id: int, service: FollowUpServiceDependency) -> Response:
    service.mark_sent(follow_up_id)
    return Response(status_code=204)


@router.post("/{follow_up_id}/dismiss", status_code=204)
def dismiss_follow_up(follow_up_id: int, service: FollowUpServiceDependency) -> Response:
    service.dismiss(follow_up_id)
    return Response(status_code=204)
