import re
from typing import Protocol

from app.core.ai import AiRequest, TaskAi, TaskType

NO_ANSWER = "NO_ANSWER"
MAXIMUM_WORDS = 120
NUMBER = re.compile(r"\d[\d,.]*")
INSTRUCTIONS = (
    "You adapt a job applicant's saved screener answers to a new question. Use only facts that "
    "appear in SAVED ANSWERS: never add a number, tool, employer or claim they do not state. "
    "Write the answer in the first person, plain text, under 80 words. If SAVED ANSWERS do not "
    f"cover the new question, reply with exactly {NO_ANSWER}."
)


class SavedAnswer(Protocol):
    @property
    def question(self) -> str: ...

    @property
    def answer(self) -> str: ...


class AnswerAdapter(Protocol):
    def adapt(self, question: str, examples: list[SavedAnswer]) -> str:
        """Returns an adapted answer, or an empty string when the examples do not cover it."""


class AiAnswerAdapter:
    def __init__(self, ai: TaskAi) -> None:
        self._ai = ai

    def adapt(self, question: str, examples: list[SavedAnswer]) -> str:
        saved = "\n\n".join(f"Q: {item.question}\nA: {item.answer}" for item in examples)
        prompt = f"SAVED ANSWERS\n{saved}\n\nNEW QUESTION\n{question}"
        reply = self._ai.complete(AiRequest(TaskType.ANSWER_ADAPTATION, INSTRUCTIONS, prompt))
        text = reply.strip()
        if not is_usable(text, saved):
            return ""
        return text


def is_usable(text: str, saved: str) -> bool:
    if not text or NO_ANSWER in text or len(text.split()) > MAXIMUM_WORDS:
        return False
    return all(figure in saved for figure in NUMBER.findall(text))
