from typing import Protocol

from pydantic import BaseModel, Field

from app.core.ai import AiRequest, TaskAi, TaskType

INSTRUCTIONS = (
    "You rate how well a job fits a candidate. Reply with only a JSON object: "
    '{"score": <integer 0-100>, "reasons": [<short strings>], "missing_skills": [<short strings>]}.'
)


SCORING_CONTEXT_TOKENS = 4096


class FitScore(BaseModel):
    score: int = Field(ge=0, le=100)
    reasons: list[str]
    missing_skills: list[str]


class FitScorer(Protocol):
    def score(self, profile_text: str, job_text: str) -> FitScore: ...


class AiFitScorer:
    def __init__(self, ai: TaskAi) -> None:
        self._ai = ai

    def score(self, profile_text: str, job_text: str) -> FitScore:
        prompt = f"CANDIDATE\n{profile_text}\n\nJOB\n{job_text}"
        request = AiRequest(
            TaskType.FIT_SCORING_FIRST_PASS,
            INSTRUCTIONS,
            prompt,
            context_tokens=SCORING_CONTEXT_TOKENS,
        )
        return self._ai.complete_structured(request, FitScore)
