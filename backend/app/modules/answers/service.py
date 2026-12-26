from dataclasses import dataclass

from app.adapters.answer_adapting import AnswerAdapter
from app.core.answer_topics import AnswerTopic, classify_question, question_key
from app.core.errors import AnswerNotFoundError
from app.modules.answers.meaning import MeaningMatcher
from app.modules.answers.profile_answers import ProfileAnswerBook, ProfileField
from app.modules.answers.repository import AnswerRepository
from app.modules.answers.schemas import (
    AnswerBook,
    AnswerChange,
    AnswerSource,
    AnswerSuggestion,
    BankAnswer,
    NewAnswer,
    NewBankAnswer,
    ProfileAnswer,
)
from app.modules.answers.starters import STARTER_QUESTIONS

EXAMPLES_PER_ADAPTATION = 3
NOT_COVERED = "Your saved answers do not cover this question yet."


@dataclass(frozen=True)
class AnswerTools:
    adapter: AnswerAdapter
    meaning: MeaningMatcher | None = None


class AnswerBankService:
    """Answers come from the profile, then the bank (by text or meaning), then the model."""

    def __init__(
        self, repository: AnswerRepository, profile: ProfileAnswerBook, tools: AnswerTools
    ) -> None:
        self._repository = repository
        self._profile = profile
        self._adapter = tools.adapter
        self._meaning = tools.meaning

    def read_book(self) -> AnswerBook:
        return AnswerBook(
            from_profile=self._profile.read(),
            saved=self._repository.list_all(),
            unanswered=[
                question
                for question in STARTER_QUESTIONS
                if self._repository.find_by_key(question_key(question)) is None
            ],
        )

    def suggest(self, question: str) -> AnswerSuggestion:
        found = self.match(question)
        if found.source == AnswerSource.NONE and not found.reason:
            return self._adapt(question, found.topic)
        return found

    def match(self, question: str) -> AnswerSuggestion:
        """Profile and saved answers only; never calls the model, so it is fast."""
        screened = self._profile.screen(question)
        topic = classify_question(question)
        if screened.answered:
            return AnswerSuggestion(
                question=question, topic=topic, answer=screened.answer, source=AnswerSource.PROFILE
            )
        if screened.needs_review:
            return AnswerSuggestion(
                question=question,
                topic=topic,
                answer="",
                source=AnswerSource.NONE,
                reason=screened.reason,
            )
        saved = self._repository.find_by_key(question_key(question)) or self._by_meaning(question)
        if saved is not None:
            self._repository.mark_used(saved.id)
            return AnswerSuggestion(
                question=question, topic=topic, answer=saved.answer, source=AnswerSource.BANK
            )
        return AnswerSuggestion(question=question, topic=topic, answer="", source=AnswerSource.NONE)

    def _by_meaning(self, question: str) -> BankAnswer | None:
        if self._meaning is None:
            return None
        return self._meaning.best(question, self._repository.list_all())

    def save(self, new: NewAnswer) -> BankAnswer:
        return self._repository.save(
            NewBankAnswer(
                topic=classify_question(new.question),
                question=new.question,
                question_key=question_key(new.question),
                answer=new.answer,
            )
        )

    def edit(self, answer_id: int, change: AnswerChange) -> BankAnswer:
        if self._repository.find(answer_id) is None:
            raise AnswerNotFoundError(answer_id)
        return self._repository.update(answer_id, change.answer)

    def change_profile_answer(self, field: ProfileField, change: AnswerChange) -> ProfileAnswer:
        return self._profile.change(field, change.answer)

    def remove(self, answer_id: int) -> None:
        if self._repository.find(answer_id) is None:
            raise AnswerNotFoundError(answer_id)
        self._repository.remove(answer_id)

    def _adapt(self, question: str, topic: AnswerTopic) -> AnswerSuggestion:
        examples = self._repository.list_for_topic(topic)[:EXAMPLES_PER_ADAPTATION]
        adapted = self._adapter.adapt(question, examples) if examples else ""
        if not adapted:
            return AnswerSuggestion(
                question=question,
                topic=topic,
                answer="",
                source=AnswerSource.NONE,
                reason=NOT_COVERED,
            )
        return AnswerSuggestion(
            question=question, topic=topic, answer=adapted, source=AnswerSource.ADAPTED
        )
