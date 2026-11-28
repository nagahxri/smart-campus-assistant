from app.ai.factory import build_assistant
from app.ai.ollama_assistant import OllamaAssistant
from app.ai.rule_based import RuleBasedAssistant
from tests.conftest import make_settings


def test_rule_based_is_the_default(tmp_path):
    assert isinstance(build_assistant(make_settings(tmp_path)), RuleBasedAssistant)


def test_ollama_settings_reach_the_assistant(tmp_path):
    settings = make_settings(
        tmp_path,
        ai_provider="ollama",
        ollama_url="http://127.0.0.1:11434/",
        ollama_model="qwen2.5:3b",
    )

    assistant = build_assistant(settings)

    assert isinstance(assistant, OllamaAssistant)
    assert assistant._chat_url == "http://127.0.0.1:11434/api/chat"
    assert assistant._model == "qwen2.5:3b"


def test_invalid_ollama_url_falls_back_to_rule_based(tmp_path):
    settings = make_settings(tmp_path, ai_provider="ollama", ollama_url="file:///etc/passwd")

    assert isinstance(build_assistant(settings), RuleBasedAssistant)
