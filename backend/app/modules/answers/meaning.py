import logging

from app.adapters.embedding import TextEmbedder
from app.core.errors import AiUnavailableError
from app.core.similarity import cosine
from app.modules.answers.schemas import BankAnswer

logger = logging.getLogger(__name__)


class MeaningMatcher:
    """Finds the saved answer whose question means the same as a new one."""

    def __init__(self, embedder: TextEmbedder, threshold: float) -> None:
        self._embedder = embedder
        self._threshold = threshold
        self._vectors: dict[str, list[float]] = {}

    def best(self, question: str, saved: list[BankAnswer]) -> BankAnswer | None:
        if not saved:
            return None
        try:
            self._learn([question, *(item.question for item in saved)])
        except AiUnavailableError as error:
            logger.warning("Matching by meaning is off: %s", error)
            return None
        asked = self._vectors[question]
        score, found = max(
            ((cosine(asked, self._vectors[item.question]), item) for item in saved),
            key=lambda pair: pair[0],
        )
        return found if score >= self._threshold else None

    def _learn(self, texts: list[str]) -> None:
        missing = list(dict.fromkeys(text for text in texts if text not in self._vectors))
        if missing:
            self._vectors.update(zip(missing, self._embedder.embed(missing), strict=True))
