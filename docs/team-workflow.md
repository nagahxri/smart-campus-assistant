# Team workflow

## Roles (suggested; swap at the kickoff meeting if skills fit better)

| Member | OS | Role | Branch | Owns |
|---|---|---|---|---|
| 1 | macOS | **Backend + integration lead**: merges PRs, keeps `main` green, owns contracts | `feature/backend-api` | `app/api/`, `app/services/`, `app/models/`, `app/main.py` |
| 2 | Windows 11 | **Frontend & demo UX**: UI, demo flow, slides | `feature/frontend` | `app/templates/`, `app/static/`, `docs/demo-script.md` |
| 3 | Windows 11 | **AI assistant**: question handling, local LLM (Ollama) integration, answer quality | `feature/ai-assistant` | `app/ai/` |
| 4 | Linux | **Hardware**: Live Lab research, bridge, signal mapping | `feature/hardware-integration` | `app/hardware/`, bridge scripts, `docs/hardware-integration.md` |

Everyone: writes tests for their area, reviews one other person's PRs, keeps their docs current.
Having two Windows members means Windows issues get found early. Ask them to test cross-platform changes.

## Rhythm

- **Stand-up every ~4 hours while awake (10 min):** done / doing next / blocked / contract changes needed.
- **Integration points** (Member 1 merges, everyone pulls `main`): see [hackathon-timeline.md](hackathon-timeline.md).
- **Feature freeze** at T+40h: only bug fixes and demo polish after that.

## Communication rules

- Announce in chat **before** touching a shared file (`schemas.py`, `main.py`, `pyproject.toml`/`uv.lock`,
  `CLAUDE.md`, `.claude/`, `.github/`) and say when you're done.
- Need a new field/endpoint from someone else? Open an issue (feature template) or ask in chat, agree on the
  shape, have the owner add it to `docs/api-contracts.md`, then both sides code against it.
  Meanwhile, code against a fake. Don't wait.
- Blocked > 30 min? Say so. Blocked on hardware? Continue on the simulator.

## Working in parallel without conflicts

- Stay in your area's files. The architecture is split so the four areas rarely touch the same file.
- Pull `main` into your branch every few hours: `git fetch origin && git merge origin/main`.
- Small PRs, merged often, beat one giant PR at hour 40.
- Use Claude Code's `/integration` before big merges and `/review` on teammates' PRs.

## Definition of done

- Works locally; `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest` pass
- Tests added for new behaviour; CI green on all three OSes
- Docs/contract updated if behaviour or interface changed
- Reviewed and merged into `main`; `main` still starts and `/health` is OK

## Using AI assistants responsibly

- Each member uses their own Claude account. Never share credentials.
- Read and understand AI-generated code before committing it. You own what you push.
- Don't let AI make sweeping changes outside your area. `CLAUDE.md` tells Claude to ask first.
- Never paste secrets into prompts.
