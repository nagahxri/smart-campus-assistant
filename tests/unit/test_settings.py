from app.core.config import Settings


def test_ollama_defaults_point_to_local_server(monkeypatch):
    for name in ("AI_PROVIDER", "OLLAMA_URL", "OLLAMA_MODEL"):
        monkeypatch.delenv(name, raising=False)

    settings = Settings(_env_file=None)

    assert settings.ai_provider == "rule_based"
    assert settings.ollama_url == "http://127.0.0.1:11434"
    assert settings.ollama_model == "llama3.2:3b"


def test_reads_ollama_settings_from_env_file(tmp_path, monkeypatch):
    for name in ("AI_PROVIDER", "OLLAMA_MODEL"):
        monkeypatch.delenv(name, raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("AI_PROVIDER=ollama\nOLLAMA_MODEL=qwen2.5:3b\n", encoding="utf-8")

    settings = Settings(_env_file=env_file)

    assert settings.ai_provider == "ollama"
    assert settings.ollama_model == "qwen2.5:3b"
