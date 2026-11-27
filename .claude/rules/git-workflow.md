# Git workflow rules

- `main` must always work. **No direct commits or pushes to `main`.** Everything goes through a PR.
- Branch per feature from up-to-date `main`: `feature/backend-api`, `feature/frontend`,
  `feature/ai-assistant`, `feature/hardware-integration` (sub-branches like `feature/frontend-ask-box` are fine).
- Small, focused commits with imperative messages: `Add ghost booking badge to room card`.
- Sync often: `git fetch origin && git merge origin/main` (or rebase if you know how) every few hours.
- Before pushing: `uv run ruff check . && uv run ruff format --check . && uv run pytest`.
- PRs: fill in the template, keep them small (< ~300 lines when possible), CI must be green, one teammate reviews.
- Announce in the team chat before changing shared files: `app/models/schemas.py`, `app/main.py`,
  `pyproject.toml`/`uv.lock`, `CLAUDE.md`, `.claude/`, `.github/`.
- Dependency changes: one person runs `uv add <pkg>` and commits `pyproject.toml` + `uv.lock` together.
  On a `uv.lock` merge conflict: take `main`'s version, then re-run `uv add`/`uv lock`.
- Never `push --force` to shared branches, never rewrite `main` history.
- Claude Code must not commit, push, merge or rebase unless the member explicitly asks it to.
