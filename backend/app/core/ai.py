from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from pydantic import BaseModel


class TaskType(StrEnum):
    JOB_PARSING = "job_parsing"
    DEDUPLICATION = "deduplication"
    EMAIL_CLASSIFICATION = "email_classification"
    EMAIL_CONFIRMATION = "email_confirmation"
    FIT_SCORING_FIRST_PASS = "fit_scoring_first_pass"
    COVER_LETTER = "cover_letter"
    TAILORED_CV = "tailored_cv"
    SCREENER_ANSWERS = "screener_answers"
    DEEP_RESEARCH = "deep_research"
    FINAL_REVIEW = "final_review"
    FACT_CHECK = "fact_check"
    CV_PARSING = "cv_parsing"
    ANSWER_ADAPTATION = "answer_adaptation"
    FOLLOW_UP_EMAIL = "follow_up_email"
    APPLICATION_EMAIL = "application_email"


class ReplyFormat(StrEnum):
    TEXT = "text"
    JSON = "json"


class ProviderTier(StrEnum):
    LOCAL_FAST = "local_fast"
    LOCAL = "local"
    PREMIUM = "premium"


DEFAULT_TIER_BY_TASK: dict[TaskType, ProviderTier] = {
    TaskType.JOB_PARSING: ProviderTier.LOCAL_FAST,
    TaskType.DEDUPLICATION: ProviderTier.LOCAL_FAST,
    TaskType.EMAIL_CLASSIFICATION: ProviderTier.LOCAL_FAST,
    TaskType.EMAIL_CONFIRMATION: ProviderTier.LOCAL,
    TaskType.FIT_SCORING_FIRST_PASS: ProviderTier.LOCAL,
    TaskType.COVER_LETTER: ProviderTier.PREMIUM,
    TaskType.TAILORED_CV: ProviderTier.PREMIUM,
    TaskType.SCREENER_ANSWERS: ProviderTier.PREMIUM,
    TaskType.DEEP_RESEARCH: ProviderTier.LOCAL,
    TaskType.FINAL_REVIEW: ProviderTier.PREMIUM,
    TaskType.CV_PARSING: ProviderTier.LOCAL,
    TaskType.FACT_CHECK: ProviderTier.LOCAL,
    TaskType.ANSWER_ADAPTATION: ProviderTier.LOCAL,
    TaskType.FOLLOW_UP_EMAIL: ProviderTier.PREMIUM,
    TaskType.APPLICATION_EMAIL: ProviderTier.PREMIUM,
}


@dataclass(frozen=True)
class AiRequest:
    task: TaskType
    instructions: str
    prompt: str
    subject: str = ""
    reply_format: ReplyFormat = ReplyFormat.TEXT
    context_tokens: int = 0


@dataclass(frozen=True)
class AiReply:
    text: str
    provider: str


class TaskAi(Protocol):
    def complete(self, request: AiRequest) -> str: ...

    def complete_attributed(self, request: AiRequest) -> AiReply: ...

    def complete_structured[ModelT: BaseModel](
        self, request: AiRequest, schema: type[ModelT]
    ) -> ModelT: ...
