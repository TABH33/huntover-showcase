from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import provide_tracker_service
from app.db.models import ApplicationStatus, ChangeSource
from app.modules.tracker import (
    ApplicationEdit,
    NewApplication,
    StatusChange,
    StatusEvent,
    StatusUpdate,
    TrackedApplication,
    TrackerService,
)

router = APIRouter(prefix="/applications", tags=["applications"])

TrackerServiceDependency = Annotated[TrackerService, Depends(provide_tracker_service)]


@router.post("", status_code=201)
def record_application(
    new: NewApplication, service: TrackerServiceDependency
) -> TrackedApplication:
    return service.record_application(new)


@router.post("/merge-duplicates")
def merge_duplicates(service: TrackerServiceDependency) -> dict[str, int]:
    return {"removed": service.merge_duplicates()}


@router.get("")
def list_applications(
    service: TrackerServiceDependency, status: ApplicationStatus | None = None
) -> list[TrackedApplication]:
    return service.list_applications(status)


@router.get("/{application_id}")
def read_application(application_id: int, service: TrackerServiceDependency) -> TrackedApplication:
    return service.get_application(application_id)


@router.patch("/{application_id}")
def edit_application(
    application_id: int, edit: ApplicationEdit, service: TrackerServiceDependency
) -> TrackedApplication:
    service.edit_application(application_id, edit)
    return service.get_application(application_id)


@router.patch("/{application_id}/status")
def change_status(
    application_id: int, change: StatusChange, service: TrackerServiceDependency
) -> TrackedApplication:
    update = StatusUpdate(status=change.status, source=ChangeSource.MANUAL, note=change.note)
    service.change_status(application_id, update)
    return service.get_application(application_id)


@router.get("/{application_id}/history")
def read_history(application_id: int, service: TrackerServiceDependency) -> list[StatusEvent]:
    return service.list_history(application_id)
