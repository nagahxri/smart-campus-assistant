# Contributing

Rules for four people working in parallel for 48 hours without breaking each other's code.

## Golden rules

1. `main` always works. **No direct commits to `main`.** Branch protection enforces this; see below.
2. One feature = one branch = one PR.
3. Small, focused commits. Push at least every couple of hours.
4. CI must be green and one teammate must approve before merging.
5. **Talk before changing shared interfaces**: `app/models/schemas.py`, `/api/v1` routes, `app/main.py`,
   `pyproject.toml`/`uv.lock`, `CLAUDE.md`, `.claude/`, `.github/`.
6. Stay in your area (see [team-workflow](docs/team-workflow.md)). If you must edit someone else's file, tell them first.

## Branches

```
main
 ├── feature/backend-api            Member 1
 ├── feature/frontend               Member 2
 ├── feature/ai-assistant           Member 3
 └── feature/hardware-integration   Member 4
```
Short-lived sub-branches are welcome: `feature/frontend-ask-box`, `fix/stale-reading-timezone`.

## Daily loop

```bash
git switch main && git pull                  # start from latest main
git switch -c feature/frontend-ask-box       # or: git switch feature/frontend
# ... work ...
uv run ruff check --fix . && uv run ruff format .
uv run pytest
git add -p                                   # review what you stage
git commit -m "Add ask box with loading state"
git push -u origin HEAD
# open a PR on GitHub, fill in the template
```

Keep your branch current with main (every few hours, and before opening a PR):
```bash
git fetch origin
git merge origin/main        # resolve conflicts, re-run tests, push
```

## Commit messages

Imperative mood, under ~72 characters: `Add ghost booking badge`, `Fix stale reading check for naive timestamps`.

## Pull requests

- Fill in the PR template, including **how you tested**.
- Under ~300 changed lines where possible. Split big work.
- Reviewer: run it locally if it touches UI or hardware. `/review` in Claude Code helps.
- Merge with **Squash and merge**. Delete the branch afterwards.

## Dependencies

Only one person changes dependencies at a time. Announce it in chat, then:
```bash
uv add <package>          # or: uv add --dev <package>
git add pyproject.toml uv.lock && git commit -m "Add <package> for <reason>"
```
Everyone else runs `uv sync` after pulling. On a `uv.lock` merge conflict: `git checkout --theirs uv.lock`
(take main's version), then run `uv lock` and commit.

## Code quality

- Follow `.claude/rules/coding-standards.md`. Ruff decides style.
- Every behaviour change has a test. Tests run offline, without hardware or API keys.
- Never commit `.env`, keys, tokens or personal IDE config. Check `git status` before committing.
- Never present simulated sensor data as hardware data.

## Setting up branch protection (repo owner, once)

GitHub → **Settings → Branches → Add branch ruleset** (or *Add rule*) for `main`:
- Require a pull request before merging (1 approval)
- Require status checks to pass: `Lint & format (Ruff)`, `Tests (ubuntu-latest)`, `Tests (windows-latest)`,
  `Tests (macos-latest)`, `App startup smoke test` (they appear after the first CI run)
- Block force pushes

With the GitHub CLI: see the commands in [docs/onboarding.md](docs/onboarding.md#creating-the-github-repository-one-person-once).
