from collections.abc import Mapping

from app.adapters.llm_provider import LLMProvider
from app.core.ai import DEFAULT_TIER_BY_TASK, ProviderTier, TaskType

WRITING_TASKS = frozenset(
    {
        TaskType.COVER_LETTER,
        TaskType.TAILORED_CV,
        TaskType.SCREENER_ANSWERS,
        TaskType.FOLLOW_UP_EMAIL,
        TaskType.APPLICATION_EMAIL,
    }
)


class ModelRouter:
    def __init__(
        self,
        local: LLMProvider,
        premium: LLMProvider | None,
        overrides: Mapping[TaskType, ProviderTier],
    ) -> None:
        self._local = local
        self._fast_local = local
        self._writing_local = local
        self._premium = premium
        self._overrides = overrides
        self._tier_by_task = {**DEFAULT_TIER_BY_TASK, **overrides}

    @property
    def local(self) -> LLMProvider:
        return self._local

    def with_fast_local(self, fast_local: LLMProvider) -> "ModelRouter":
        router = ModelRouter(self._local, self._premium, self._overrides)
        router._fast_local = fast_local
        router._writing_local = self._writing_local
        return router

    def with_writing_local(self, writing_local: LLMProvider) -> "ModelRouter":
        router = ModelRouter(self._local, self._premium, self._overrides)
        router._fast_local = self._fast_local
        router._writing_local = writing_local
        return router

    def local_for(self, task: TaskType) -> LLMProvider:
        return self._writing_local if task in WRITING_TASKS else self._local

    def choose(self, task: TaskType) -> LLMProvider:
        tier = self._tier_by_task[task]
        if tier == ProviderTier.PREMIUM and self._premium is not None:
            return self._premium
        if tier == ProviderTier.LOCAL_FAST:
            return self._fast_local
        return self.local_for(task)
