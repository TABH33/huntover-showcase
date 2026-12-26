import asyncio
import tempfile
from collections.abc import Callable
from dataclasses import dataclass

from app.adapters.llm_provider import LLMReply, LLMRequest, TokenUsage
from app.adapters.response_archive import NoResponseArchive, RawReply, ResponseArchive
from app.core.ai import ProviderTier
from app.core.errors import AiReplyError, AiUnavailableError, UsageLimitReachedError

RATE_LIMIT_STATUS = 429
TRUNCATED = "max_tokens"
# Room for a batch of letters; the CLI default would cut a long reply short.
MAXIMUM_OUTPUT_TOKENS = "16000"
LIMIT_WORDS = ("usage limit", "rate limit", "limit reached", "too many requests", "overloaded")
SIGN_IN_WORDS = ("not logged in", "login", "log in", "sign in", "authentication", "unauthorized")
SIGN_IN_HINT = "sign in once with: docker compose exec -it api python -m app.adapters.claude_login"
# Measured: with the CLI defaults an empty prompt cost 66,459 tokens (skills, plugins, MCP and
# thinking setup); with these switched off it costs about 600.
LEAN_SESSION = {
    "skills": [],
    "plugins": [],
    "strict_mcp_config": True,
    "thinking": {"type": "disabled"},
}


@dataclass(frozen=True)
class AgentAnswer:
    text: str
    input_tokens: int
    output_tokens: int
    failed: bool = False
    status: int | None = None
    detail: str = ""
    cache_read_tokens: int = 0
    stop_reason: str = ""


class AgentRunner:
    """One text-in, text-out call to the signed-in Claude Code CLI, with every tool disabled."""

    def __init__(
        self,
        model: str,
        ask: "Callable[[str, str, str], AgentAnswer] | None" = None,
        effort: str = "",
    ):
        self._model = model
        self._effort = effort
        self._ask = ask or self._ask_through_sdk

    def run(self, instructions: str, prompt: str) -> AgentAnswer:
        return self._ask(self._model, instructions, prompt)

    def _ask_through_sdk(self, model: str, instructions: str, prompt: str) -> AgentAnswer:
        return asyncio.run(_query_sdk(model, self._effort, Question(instructions, prompt)))


@dataclass(frozen=True)
class Question:
    instructions: str
    prompt: str


async def _query_sdk(model: str, effort: str, question: Question) -> AgentAnswer:
    from claude_agent_sdk import (  # noqa: PLC0415 - optional heavy dependency, imported on use
        ClaudeAgentOptions,
        CLINotFoundError,
        ProcessError,
        ResultMessage,
        query,
    )

    answer = AgentAnswer("", 0, 0, failed=True, detail="Claude returned no result")
    with tempfile.TemporaryDirectory() as empty_directory:
        options = ClaudeAgentOptions(
            model=model,
            system_prompt=question.instructions,
            tools=[],
            max_turns=1,
            setting_sources=[],
            cwd=empty_directory,
            env={"CLAUDE_CODE_MAX_OUTPUT_TOKENS": MAXIMUM_OUTPUT_TOKENS},
            effort=effort or None,
            **LEAN_SESSION,
        )
        try:
            async for message in query(prompt=question.prompt, options=options):
                if isinstance(message, ResultMessage):
                    answer = _answer_from(message)
        except CLINotFoundError as error:
            raise AiUnavailableError("the Claude Code CLI is not installed") from error
        except ProcessError as error:
            answer = AgentAnswer("", 0, 0, failed=True, detail=str(error))
    return answer


def _answer_from(message) -> AgentAnswer:
    usage = message.usage or {}
    return AgentAnswer(
        text=message.result or "",
        input_tokens=usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        failed=bool(message.is_error),
        status=message.api_error_status,
        detail=" ".join([message.result or "", *(message.errors or [])]).strip(),
        cache_read_tokens=usage.get("cache_read_input_tokens", 0),
        stop_reason=message.stop_reason or "",
    )


class ClaudeSubscriptionProvider:
    """Owner-only: uses the Claude plan the owner signed in with; never retries on a limit."""

    name = "claude-subscription"
    tier = ProviderTier.PREMIUM

    def __init__(self, runner: AgentRunner, archive: ResponseArchive | None = None) -> None:
        self._runner = runner
        self._archive = archive or NoResponseArchive()

    def complete(self, request: LLMRequest) -> LLMReply:
        answer = self._runner.run(request.instructions, request.prompt)
        if answer.failed:
            raise_for_failure(answer)
        usage = TokenUsage(answer.input_tokens, answer.output_tokens, answer.cache_read_tokens)
        self._archive.save(RawReply(request.instructions, answer.text, answer.stop_reason, usage))
        if answer.stop_reason == TRUNCATED:
            raise AiReplyError("The Claude reply was cut off at the output limit")
        return LLMReply(answer.text, usage)


def raise_for_failure(answer: AgentAnswer) -> None:
    detail = answer.detail.lower()
    if answer.status == RATE_LIMIT_STATUS or any(word in detail for word in LIMIT_WORDS):
        raise UsageLimitReachedError(None)
    if any(word in detail for word in SIGN_IN_WORDS):
        raise AiUnavailableError(f"Claude is not signed in; {SIGN_IN_HINT}")
    raise AiReplyError(f"The Claude subscription call failed: {answer.detail[:200]}")


@dataclass(frozen=True)
class SubscriptionSetup:
    model: str
    effort: str = ""
    archive: ResponseArchive | None = None


def build_subscription_provider(setup: SubscriptionSetup) -> ClaudeSubscriptionProvider:
    return ClaudeSubscriptionProvider(AgentRunner(setup.model, effort=setup.effort), setup.archive)
