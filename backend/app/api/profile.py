from typing import Annotated

from fastapi import APIRouter, Depends, UploadFile
from fastapi.responses import JSONResponse

from app.api.dependencies import provide_profile_service
from app.api.identity import CurrentUserId
from app.api.job_dependencies import provide_cv_launcher
from app.db.models import ProfileData
from app.modules.profile import CvLauncher, CvUpload, ProfileService

router = APIRouter(prefix="/profile", tags=["profile"])

ProfileServiceDependency = Annotated[ProfileService, Depends(provide_profile_service)]
LauncherDependency = Annotated[CvLauncher, Depends(provide_cv_launcher)]


@router.get("")
def read_profile(service: ProfileServiceDependency) -> ProfileData:
    return service.get_profile()


@router.post("/import", status_code=202)
async def import_cv(
    file: UploadFile, launcher: LauncherDependency, user_id: CurrentUserId
) -> JSONResponse:
    upload = CvUpload(user_id, file.filename or "cv", await file.read())
    return JSONResponse(launcher.import_cv(upload).model_dump(mode="json"), status_code=202)


@router.post("/cv", status_code=202)
async def replace_cv(
    file: UploadFile, launcher: LauncherDependency, user_id: CurrentUserId
) -> JSONResponse:
    upload = CvUpload(user_id, file.filename or "cv", await file.read())
    return JSONResponse(launcher.replace_cv(upload).model_dump(mode="json"), status_code=202)


@router.put("")
def replace_profile(data: ProfileData, service: ProfileServiceDependency) -> ProfileData:
    service.save_profile(data)
    return service.get_profile()
