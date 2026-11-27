---
name: review
description: Review code changes (current branch diff, a PR, or given files) for correctness, security, cross-platform issues and test coverage. Read-only unless the user explicitly asks for fixes.
---

# /review — code review (read-only)

Target: $ARGUMENTS  (default: `git diff origin/main...HEAD` plus uncommitted changes)

**Do not modify any files unless the user explicitly asks you to.** This is a review, not a fix.

1. Determine the diff: `git fetch origin` (if a remote exists), then `git diff origin/main...HEAD`
   and `git diff`. Read the changed files in full, plus callers/callees as needed.
2. Check each area and note concrete findings with `file:line`:
   - **Correctness:** logic errors, wrong status classification, unhandled `None`, off-by-one times,
     naive vs aware datetimes, wrong HTTP status codes.
   - **Edge cases:** missing sensor data, stale readings, unknown room IDs, empty input, hardware down,
     AI provider failing.
   - **Security:** secrets in code or logs, missing input validation, `innerHTML` with data,
     SQL built with strings, token checks not using `compare_digest`.
   - **Honesty of data:** simulated readings must never be labelled or presented as hardware.
   - **Cross-platform:** hard-coded paths/separators, missing `encoding="utf-8"`, shell-specific calls,
     `.sh` changed without its `.ps1` twin, case-sensitive file name issues.
   - **Contracts:** changes to `app/models/schemas.py` or `/api/v1` routes not reflected in
     `docs/api-contracts.md`; breaking changes not announced.
   - **Tests:** new behaviour without tests; tests needing hardware/network/API keys.
   - **Conventions:** `.claude/rules/coding-standards.md` (logging, error handling, structure).
3. Optionally run `uv run ruff check .`, `uv run ruff format --check .` and `uv run pytest`
   (these do not modify files) and include the real results.
4. Report findings ranked: **Blocking** → **Should fix** → **Nits**. For each: file:line, problem,
   concrete scenario where it breaks, suggested fix. Say plainly if you found nothing blocking.
