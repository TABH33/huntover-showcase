from datetime import UTC, datetime, timedelta

import anthropic
import httpx

from app.adapters.llm_provider import LLMReply, LLMRequest, TokenUsage
from app.core.ai import ProviderTier
from app.core.errors import AiReplyError, AiUnavailableError, UsageLimitReachedError

MAXIMUM_REPLY_TOKENS = 1200


class ClaudeProvider:
    name = "claude"
    tier = ProviderTier.PREMIUM

    def __init__(self, client: anthropic.Anthropic, model: str) -> None:
        self._client = client
        self._model = model

    def complete(self, request: LLMRequest) -> LLMReply:
        try:
            reply = self._client.messages.create(
                model=self._model,
                max_tokens=MAXIMUM_REPLY_TOKENS,
                system=request.instructions,
                messages=[{"role": "user", "content": request.prompt}],
            )
        except anthropic.RateLimitError as error:
            raise UsageLimitReachedError(find_retry_time(error.response)) from error
        except anthropic.AuthenticationError as error:
            raise AiUnavailableError("the Claude credentials were rejected") from error
        except anthropic.APIError as error:
            raise AiReplyError(f"The Claude API call failed: {error}") from error
        text = "".join(block.text for block in reply.content if block.type == "text")
        return LLMReply(text, TokenUsage(reply.usage.input_tokens, reply.usage.output_tokens))


def find_retry_time(response: httpx.Response) -> datetime | None:
    seconds = response.headers.get("retry-after", "")
    if not seconds.isdigit():
        return None
    return datetime.now(UTC) + timedelta(seconds=int(seconds))


def build_claude_provider(api_key: str, model: str) -> ClaudeProvider:
    return ClaudeProvider(anthropic.Anthropic(api_key=api_key, max_retries=0), model)
