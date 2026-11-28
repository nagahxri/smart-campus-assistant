from app.core.config import Settings


def test_reads_anthropic_api_key_from_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("ANTHROPIC_API_KEY=sk-test-from-env-file\n", encoding="utf-8")

    settings = Settings(_env_file=env_file)

    assert settings.anthropic_api_key.get_secret_value() == "sk-test-from-env-file"


def test_anthropic_api_key_is_hidden_in_repr():
    settings = Settings(_env_file=None, anthropic_api_key="sk-test-secret")

    assert "sk-test-secret" not in repr(settings)


def test_anthropic_api_key_defaults_to_empty(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    settings = Settings(_env_file=None)

    assert settings.anthropic_api_key.get_secret_value() == ""
