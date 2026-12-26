from typing import Annotated

from fastapi import APIRouter, Depends
from starlette.responses import Response

from app.api.action_dependencies import (
    provide_action_center_service,
    provide_ad_paste_workflow,
    provide_application_actions,
    provide_review_actions,
)
from app.modules.action_center import (
    ActionCenterService,
    ActionItem,
    AdPasteWorkflow,
    ApplicationActions,
    PasteAdResult,
    ReviewActions,
)
from app.modules.inbox import PastedAd
from app.modules.tracker import TrackedApplication

router = APIRouter(prefix="/action-center", tags=["action center"])

ActionCenterDependency = Annotated[ActionCenterService, Depends(provide_action_center_service)]
PasteDependency = Annotated[AdPasteWorkflow, Depends(provide_ad_paste_workflow)]
ApplicationActionsDependency = Annotated[ApplicationActions, Depends(provide_application_actions)]
ReviewActionsDependency = Annotated[ReviewActions, Depends(provide_review_actions)]


@router.get("")
def list_action_items(service: ActionCenterDependency) -> list[ActionItem]:
    return service.list_items()


@router.post("/jobs/{job_id}/ad")
def paste_ad(job_id: int, ad: PastedAd, workflow: PasteDependency) -> PasteAdResult:
    return workflow.paste(job_id, ad.description)


@router.post("/jobs/{job_id}/applied", status_code=201)
def mark_applied(job_id: int, actions: ApplicationActionsDependency) -> TrackedApplication:
    return actions.mark_applied(job_id)


@router.delete("/jobs/{job_id}/applied", status_code=204)
def undo_applied(job_id: int, actions: ApplicationActionsDependency) -> Response:
    actions.undo_applied(job_id)
    return Response(status_code=204)


@router.post("/applications/{application_id}/handled")
def acknowledge_activity(
    application_id: int, actions: ApplicationActionsDependency
) -> TrackedApplication:
    return actions.acknowledge_activity(application_id)


@router.post("/review/{item_id}/track", status_code=201)
def track_review_item(item_id: int, actions: ReviewActionsDependency) -> TrackedApplication:
    return actions.track(item_id)


@router.post("/review/{item_id}/dismiss", status_code=204)
def dismiss_review_item(item_id: int, actions: ReviewActionsDependency) -> Response:
    actions.dismiss(item_id)
    return Response(status_code=204)
