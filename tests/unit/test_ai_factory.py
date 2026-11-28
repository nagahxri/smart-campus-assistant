import pytest

from app.ai.factory import build_assistant
from app.ai.rule_based import RuleBasedAssistant
from tests.conftest import make_settings


def test_anthropic_without_key_uses_rule_based(tmp_path):
    settings = make_settings(tmp_path, ai_provider="anthropic", anthropic_api_key="")

    assert isinstance(build_assistant(settings), RuleBasedAssistant)


def test_api_key_from_settings_reaches_the_client(tmp_path):
    pytest.importorskip("anthropic")  # optional extra: uv sync --extra ai
    from app.ai.anthropic_assistant import AnthropicAssistant

    settings = make_settings(tmp_path, ai_provider="anthropic", anthropic_api_key="sk-test-key")

    assistant = build_assistant(settings)

    assert isinstance(assistant, AnthropicAssistant)
    assert assistant._client.api_key == "sk-test-key"
