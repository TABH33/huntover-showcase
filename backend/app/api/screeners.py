from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import provide_screener_service
from app.modules.screeners import ScreenerAnswer, ScreenerService

router = APIRouter(prefix="/screeners", tags=["screeners"])


class ScreenerQuestion(BaseModel):
    question: str


@router.post("/answer")
def answer_question(
    body: ScreenerQuestion, service: Annotated[ScreenerService, Depends(provide_screener_service)]
) -> ScreenerAnswer:
    return service.answer(body.question)
