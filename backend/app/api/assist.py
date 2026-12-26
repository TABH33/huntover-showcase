from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, Depends
from starlette.responses import Response

from app.adapters.cv_store import CvStore
from app.api.dependencies import (
    provide_cv_store,
    provide_document_service,
    provide_inbox_service,
    provide_profile_service,
)
from app.modules.assist import AssistPack, AssistService
from app.modules.documents import DocumentService
from app.modules.inbox import InboxService
from app.modules.profile import ProfileService

router = APIRouter(prefix="/assist", tags=["assisted apply"])

PDF_MEDIA_TYPE = "application/pdf"
WORD_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
DOCUMENT_MEDIA_TYPES = {".pdf": PDF_MEDIA_TYPE, ".docx": WORD_MEDIA_TYPE}


def provide_assist_service(
    profiles: Annotated[ProfileService, Depends(provide_profile_service)],
    jobs: Annotated[InboxService, Depends(provide_inbox_service)],
    documents: Annotated[DocumentService, Depends(provide_document_service)],
) -> AssistService:
    return AssistService(profiles, jobs, documents)


@router.get("/jobs/{job_id}")
def read_assist_pack(
    job_id: int, service: Annotated[AssistService, Depends(provide_assist_service)]
) -> AssistPack:
    return service.pack(job_id)


@router.get("/cv")
def download_cv(
    profiles: Annotated[ProfileService, Depends(provide_profile_service)],
    store: Annotated[CvStore, Depends(provide_cv_store)],
) -> Response:
    stored_name = profiles.get_profile().cv_file
    media_type = DOCUMENT_MEDIA_TYPES.get(PurePath(stored_name).suffix.lower(), PDF_MEDIA_TYPE)
    return Response(content=store.read(stored_name), media_type=media_type)
