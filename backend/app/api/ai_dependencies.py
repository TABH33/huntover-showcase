import threading
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from fastapi import Depends

from app.adapters.claude_provider import build_claude_provider
from app.adapters.claude_subscription_provider import (
    SubscriptionSetup,
    build_subscription_provider,
)
from app.adapters.fallback_provider import FallbackProvider
from app.adapters.llm_provider import LLMProvider
from app.adapters.ollama_provider import build_ollama_provider
from app.adapters.response_archive import FileResponseArchive
from app.adapters.serialized_provider import SerializedProvider
from app.api.identity import CurrentUserId, SessionDependency
from app.core.config import PremiumMode, load_settings
from app.modules.ai import (
    AiService,
    LoggingNotifier,
    ModelRouter,
    SqlUsageRepository,
    TokenPrice,
    UsageCaps,
    UsageGuard,
    UsagePolicy,
)


@lru_cache
def local_model_turnstile() -> threading.BoundedSemaphore:
    return threading.BoundedSemaphore(load_settings().local_model_concurrency)


def provide_local_provider() -> LLMProvider:
    settings = load_settings()
    model = build_ollama_provider(settings.ollama_base_url, settings.ollama_model)
    smaller = build_ollama_provider(settings.ollama_base_url, settings.ollama_fast_model)
    return SerializedProvider(FallbackProvider(model, smaller), local_model_turnstile())


def provide_fast_local_provider() -> LLMProvider:
    settings = load_settings()
    model = build_ollama_provider(settings.ollama_base_url, settings.ollama_fast_model)
    return SerializedProvider(model, local_model_turnstile())


def provide_writing_local_provider() -> LLMProvider:
    settings = load_settings()
    model = build_ollama_provider(settings.ollama_base_url, settings.ollama_writing_model)
    return SerializedProvider(model, local_model_turnstile())


def provide_premium_provider(user_id: CurrentUserId) -> LLMProvider | None:
    settings = load_settings()
    if settings.premium_provider == PremiumMode.SUBSCRIPTION:
        owns_subscription = user_id == settings.subscription_owner_user_id
        return (
            build_subscription_provider(
                SubscriptionSetup(
                    settings.premium_model,
                    settings.premium_effort,
                    FileResponseArchive(Path(settings.premium_responses_dir) / str(user_id)),
                )
            )
            if owns_subscription
            else None
        )
    if settings.premium_provider == PremiumMode.NONE or not settings.anthropic_api_key:
        return None
    return build_claude_provider(settings.anthropic_api_key, settings.premium_model)


def provide_usage_policy() -> UsagePolicy:
    settings = load_settings()
    return UsagePolicy(
        caps=UsageCaps(
            premium_calls_per_day=settings.premium_calls_per_day,
            premium_tokens_per_day=settings.premium_tokens_per_day,
            monthly_budget_aud=settings.premium_monthly_budget_aud,
        ),
        price=TokenPrice(
            input_aud_per_million=settings.premium_input_aud_per_million,
            output_aud_per_million=settings.premium_output_aud_per_million,
        ),
        default_pause=timedelta(hours=settings.limit_pause_hours),
    )


def provide_usage_guard(
    session: SessionDependency,
    user_id: CurrentUserId,
    policy: Annotated[UsagePolicy, Depends(provide_usage_policy)],
) -> UsageGuard:
    return UsageGuard(SqlUsageRepository(session, user_id), policy)


@dataclass(frozen=True)
class LocalModels:
    standard: LLMProvider
    fast: LLMProvider
    writing: LLMProvider


def provide_local_models(
    standard: Annotated[LLMProvider, Depends(provide_local_provider)],
    fast: Annotated[LLMProvider, Depends(provide_fast_local_provider)],
    writing: Annotated[LLMProvider, Depends(provide_writing_local_provider)],
) -> LocalModels:
    return LocalModels(standard, fast, writing)


def provide_model_router(
    models: Annotated[LocalModels, Depends(provide_local_models)],
    premium: Annotated[LLMProvider | None, Depends(provide_premium_provider)],
) -> ModelRouter:
    router = ModelRouter(models.standard, premium, load_settings().routing_overrides)
    return router.with_fast_local(models.fast).with_writing_local(models.writing)


def provide_ai_service(
    user_id: CurrentUserId,
    router: Annotated[ModelRouter, Depends(provide_model_router)],
    guard: Annotated[UsageGuard, Depends(provide_usage_guard)],
) -> AiService:
    return AiService(router, guard, LoggingNotifier(user_id))
