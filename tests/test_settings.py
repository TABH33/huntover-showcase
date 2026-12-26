import pytest

from app.core.ai import ProviderTier, TaskType
from app.core.config import PremiumMode, Settings


def test_defaults_are_local_only_with_safe_caps() -> None:
    settings = Settings(_env_file=None)

    assert settings.premium_provider == PremiumMode.NONE
    assert settings.premium_calls_per_day == 20
    assert settings.ollama_model == "qwen3:4b"


def test_routing_rules_can_be_overridden_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ROUTING_OVERRIDES", '{"cover_letter": "local"}')

    settings = Settings(_env_file=None)

    assert settings.routing_overrides == {TaskType.COVER_LETTER: ProviderTier.LOCAL}
