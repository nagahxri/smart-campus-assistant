---
name: feature
description: Implement a feature in the Smart Campus Room Assistant following project architecture, conventions and tests. Use when asked to build, add or implement functionality.
---

# /feature — implement a feature

Feature request: $ARGUMENTS

Follow these steps in order. Do not skip the inspection step.

1. **Inspect first.** Read `CLAUDE.md`, the relevant `.claude/rules/*.md`, and the files in the area
   you will touch. Check `docs/api-contracts.md` if the feature crosses frontend/backend/hardware/AI.
   Run `git status` and `git branch --show-current`. If on `main`, stop and ask which feature branch to use.
2. **Plan briefly.** List affected files, dependencies on other members' areas, and whether a shared
   contract (`app/models/schemas.py`, `/api/v1` routes, `main.py`, `pyproject.toml`) must change.
   If a shared contract or dependency change is needed, **ask before doing it**.
3. **Implement** following existing patterns: thin routes → `app/services/`; hardware only via
   `SensorAdapter`; AI only via `Assistant`. Keep simulated vs hardware data clearly labelled.
   Never invent PSoC Edge E84 / Live Lab capabilities.
4. **Test.** Add or update unit tests (`tests/unit/`) and/or integration tests (`tests/integration/`)
   using the fixtures in `tests/conftest.py`. Tests must work offline without hardware.
5. **Verify.** Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`.
   Fix failures you caused. Report results exactly; never claim a pass you did not run.
6. **Docs.** If you changed an endpoint, model, env var or command, update `docs/api-contracts.md`,
   `.env.example`, README or `CLAUDE.md` accordingly.
7. **Summarize:** changed files (one line each), test results with counts, remaining work / TODOs,
   anything the team must know (e.g. contract changes). Do not commit unless asked.
