---
name: testing
description: Identify, write and run the right unit and integration tests for a change, and report results accurately. Use when asked to test, add tests, or check whether tests pass.
---

# /testing — write and run tests

Scope: $ARGUMENTS  (default: the current branch's changes)

1. Identify what changed (`git diff origin/main...HEAD`, `git diff`) and which behaviours need tests.
2. Choose test level: pure logic → `tests/unit/`; HTTP endpoints / wiring → `tests/integration/`
   using the `client` / `ingest_client` fixtures from `tests/conftest.py`.
3. Write missing tests: one behaviour per test, descriptive names, no hardware, no network,
   no real API keys. Use the simulator or a tiny fake class. Hardware-only tests get
   `@pytest.mark.hardware`.
4. Run, in this order, and capture the real output:
   - `uv run ruff check .`
   - `uv run ruff format --check .`
   - `uv run pytest` (or a narrower path first, then the full suite)
5. Report accurately:
   - exact counts (passed / failed / skipped / errors),
   - every failure with test name and the key assertion/traceback lines,
   - whether a failure is caused by this change or pre-existing.
   **Never say tests passed if they were not executed in this session.** If something could not be run
   (e.g. a Windows-only path on macOS), say so and point to CI.
6. Do not "fix" a failing test by weakening its assertion unless the user agrees the test was wrong.
