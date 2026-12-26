from dataclasses import replace

from pydantic import BaseModel, ValidationError

from app.adapters.llm_provider import LLMProvider, LLMReply, LLMRequest
from app.core.ai import AiReply, AiRequest, ProviderTier, ReplyFormat
from app.core.errors import AiReplyError, UsageLimitReachedError
from app.modules.ai.notifier import UserNotifier
from app.modules.ai.router import ModelRouter
from app.modules.ai.usage import UsageGuard

MAXIMUM_STRUCTURED_ATTEMPTS = 3
CORRECTION_PROMPT = (
    "\n\nYour previous reply was not valid: {problem}\n"
    "Reply again with only the JSON object, matching the requested fields exactly."
)


class AiService:
    def __init__(self, router: ModelRouter, guard: UsageGuard, notifier: UserNotifier) -> None:
        self._router = router
        self._guard = guard
        self._notifier = notifier

    def complete(self, request: AiRequest) -> str:
        return self.complete_attributed(request).text

    def complete_attributed(self, request: AiRequest) -> AiReply:
        provider = self._router.choose(request.task)
        if provider.tier == ProviderTier.PREMIUM:
            return self._complete_premium(provider, request)
        return AiReply(self._ask(provider, request).text, provider.name)

    def complete_structured[ModelT: BaseModel](
        self, request: AiRequest, schema: type[ModelT]
    ) -> ModelT:
        problem = ""
        for _ in range(MAXIMUM_STRUCTURED_ATTEMPTS):
            attempt = replace(
                request,
                prompt=request.prompt
                + (CORRECTION_PROMPT.format(problem=problem) if problem else ""),
                reply_format=ReplyFormat.JSON,
            )
            try:
                return parse_json_reply(self.complete(attempt), schema)
            except AiReplyError as error:
                problem = str(error)
        raise AiReplyError(
            f"The model did not produce valid output after {MAXIMUM_STRUCTURED_ATTEMPTS} attempts."
        )

    def _complete_premium(self, provider: LLMProvider, request: AiRequest) -> AiReply:
        local = self._router.local_for(request.task)
        verdict = self._guard.check_premium_allowed()
        if not verdict.allowed:
            return AiReply(self._ask(local, request).text, local.name)
        try:
            reply = self._ask(provider, request)
        except UsageLimitReachedError as limit:
            self._fall_back_after_limit(limit, request)
            return AiReply(self._ask(local, request).text, local.name)
        self._guard.record_premium_call(provider.name, request.task, reply.usage)
        return AiReply(reply.text, provider.name)

    def _fall_back_after_limit(self, limit: UsageLimitReachedError, request: AiRequest) -> None:
        resume_at = self._guard.pause_premium(limit.retry_after)
        self._guard.queue_for_premium_retry(request.task, request.subject)
        self._notifier.notify(
            f"The premium AI limit was reached. Work continues on the local model, and "
            f"premium tasks will be retried after {resume_at:%Y-%m-%d %H:%M}."
        )

    @staticmethod
    def _ask(provider: LLMProvider, request: AiRequest) -> LLMReply:
        return provider.complete(
            LLMRequest(
                request.instructions,
                request.prompt,
                request.reply_format,
                request.context_tokens,
            )
        )


def parse_json_reply[ModelT: BaseModel](text: str, schema: type[ModelT]) -> ModelT:
    start, end = text.find("{"), text.rfind("}")
    try:
        return schema.model_validate_json(text[start : end + 1])
    except ValidationError as error:
        raise AiReplyError(
            f"the reply did not match the schema ({error.error_count()} problems)"
        ) from error
