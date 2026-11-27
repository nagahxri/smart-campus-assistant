---
name: integration
description: Integrate work from multiple team members' branches - check interfaces, API contracts, imports and dependencies, run the full suite, and report integration risks. Use before merging feature branches or when combining work.
---

# /integration — combine team members' work

Branches / PRs to integrate: $ARGUMENTS  (default: all `origin/feature/*` branches against `origin/main`)

Do not merge, rebase, push or resolve conflicts on shared branches unless the user explicitly asks.
Prefer working in a throwaway local branch (e.g. `integration/check`) if a trial merge is needed.

1. `git fetch origin`; list branches and their commits ahead of main
   (`git log --oneline origin/main..origin/<branch>`).
2. **Contracts:** diff `app/models/schemas.py`, `app/api/`, `docs/api-contracts.md` across branches.
   Flag renamed/removed/retyped fields, changed paths or status codes, and frontend code (`app/static/js`)
   that expects fields the backend doesn't provide (and vice versa).
3. **Interfaces:** check `SensorAdapter` (`app/hardware/base.py`) and `Assistant` (`app/ai/base.py`)
   implementations still match their base classes; factories still build every mode.
4. **Imports & dependencies:** `pyproject.toml` / `uv.lock` changes on multiple branches (likely conflicts),
   new imports of packages not declared, cross-area imports that break isolation
   (e.g. `app/api` importing a board-specific module).
5. **Trial merge** (only if allowed): create `integration/check` from `origin/main`, merge branches one by one,
   note conflicts per file. Then `uv sync`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest`.
6. **Report:** per branch — ready / conflicts / contract mismatch; full test results with real counts;
   ranked integration risks with concrete fixes and which owner should act; recommended merge order
   (usually: backend-api → hardware-integration → ai-assistant → frontend).
