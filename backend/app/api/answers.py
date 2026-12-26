from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from starlette.responses import Response

from app.api.dependencies import provide_answer_service
from app.modules.answers import (
    AnswerBankService,
    AnswerBook,
    AnswerChange,
    AnswerSuggestion,
    BankAnswer,
    NewAnswer,
    ProfileAnswer,
    ProfileField,
)

router = APIRouter(prefix="/answers", tags=["answer bank"])

AnswerServiceDependency = Annotated[AnswerBankService, Depends(provide_answer_service)]


class QuestionToSuggest(BaseModel):
    question: str


@router.get("")
def read_answer_book(service: AnswerServiceDependency) -> AnswerBook:
    return service.read_book()


@router.post("/suggest")
def suggest_answer(body: QuestionToSuggest, service: AnswerServiceDependency) -> AnswerSuggestion:
    return service.suggest(body.question)


@router.post("/match")
def match_answer(body: QuestionToSuggest, service: AnswerServiceDependency) -> AnswerSuggestion:
    return service.match(body.question)


@router.post("", status_code=201)
def save_answer(new: NewAnswer, service: AnswerServiceDependency) -> BankAnswer:
    return service.save(new)


@router.put("/profile/{field}")
def change_profile_answer(
    field: ProfileField, change: AnswerChange, service: AnswerServiceDependency
) -> ProfileAnswer:
    return service.change_profile_answer(field, change)


@router.put("/{answer_id}")
def edit_answer(
    answer_id: int, change: AnswerChange, service: AnswerServiceDependency
) -> BankAnswer:
    return service.edit(answer_id, change)


@router.delete("/{answer_id}", status_code=204)
def remove_answer(answer_id: int, service: AnswerServiceDependency) -> Response:
    service.remove(answer_id)
    return Response(status_code=204)
