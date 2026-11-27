# Testing rules

- Every feature or bug fix comes with a test. Logic → `tests/unit/`, HTTP behaviour → `tests/integration/`.
- Use the fixtures in `tests/conftest.py` (`client`, `ingest_client`, `make_settings`). Each test gets a
  temporary SQLite DB and ignores the developer's `.env`.
- Tests must run offline, without the PSoC board, without API keys, on Windows/macOS/Linux.
  Use the simulator or a small fake class; never call the real Anthropic API or Live Lab from tests.
- Tests that truly need hardware get `@pytest.mark.hardware` and are skipped by default.
- Arrange / act / assert, one behaviour per test, descriptive names (`test_no_sensor_data_is_unknown_never_free`).
- Before reporting "done": `uv run ruff check . && uv run ruff format --check . && uv run pytest`.
- **Never claim tests pass unless you ran them in this session.** Report the exact counts and any failures
  verbatim. If you could not run something, say so.
