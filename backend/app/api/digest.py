from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.digest_dependencies import provide_digest_service
from app.modules.digest import Digest, DigestService

router = APIRouter(prefix="/digest", tags=["digest"])


@router.get("")
def read_digest(service: Annotated[DigestService, Depends(provide_digest_service)]) -> Digest:
    return service.build()
