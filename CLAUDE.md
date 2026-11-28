# CLAUDE.md — Smart Campus Room Assistant

Shared instructions for Claude Code on all four team laptops. Keep this file accurate:
if you change architecture, commands or contracts, update it in the same PR.

## Project

48-hour university hackathon (team of four, Austria — times in CET/CEST, Europe/Vienna).

**Challenge:** an interactive assistant that solves one everyday problem in shared campus rooms,
using the **Infineon PSoC™ Edge E84** board via **Infineon Live Lab** (remote hardware;
simulated signals are allowed). The demo must show one scenario end to end:
problem → user asks assistant → board provides meaningful input → assistant processes → useful answer.

**Our scenario (current plan):** *ghost bookings & genuinely free rooms.* Bookings come from
SQLite; presence comes from a sensor adapter. Status per room:
`free` | `occupied` | `ghost_booking` (booked, nobody detected) | `unknown` (no data — never guess).

## Architecture (one FastAPI process, no microservices)

```
browser (Jinja2 page + app.js) ──HTTP──> app/api/*  (thin routes)
                                             │
              app/services/rooms.py  (business logic: bookings + presence → status)
                 │                         │                         │
 app/services/repository.py      app/hardware/  (SensorAdapter)    app/ai/  (Assistant)
        (SQLite)                  simulated | ingest | fallback     rule_based | ollama
                                       ▲
         hardware bridge ──POST /api/v1/sensors/readings (X-Ingest-Token)
```

- `app/main.py` — `create_app(settings)` factory; wires services onto `app.state`.
- `app/core/` — config (`Settings`, env vars / `.env`) and logging.
- `app/models/schemas.py` — Pydantic models = **the API contract** (docs/api-contracts.md).
- `app/hardware/` — `base.py` interface, `simulated.py`, `ingest.py`, `factory.py`. All board-specific code lives here and nowhere else.
- `app/ai/` — `base.py` interface, `rule_based.py` (default, offline), `ollama_assistant.py` (optional local LLM), `room_facts.py` (equipment/requirements), `prompt.py` (privacy-safe LLM payload + reply checks).
- `app/api/` — routers: `health`, `rooms` (incl. `GET /rooms/{id}/board`), `bookings` (incl. board events `check-in` / `ghost`), `sensors`, `assistant`, `lost_found`, `pages`.
- `app/services/board.py` — flat booking view for the room board; `firmware/velxio_room_board/` — simulated XIAO ESP32-S3 Sense sketch (docs/velxio-board.md).
- `app/services/bookings.py` — room booking: request → parameterised SQL; rules in `docs/booking.md`.
- `tests/` — `unit/`, `integration/`, `test_health.py`, fixtures in `conftest.py`.

## Stack

Python 3.12 (pinned in `.python-version`) · FastAPI · Uvicorn · Jinja2 + plain HTML/CSS/JS (no build step) ·
SQLite via stdlib `sqlite3` · pydantic-settings · uv · pytest + httpx2 (TestClient) · Ruff · optional local Ollama server (called via stdlib HTTP, no SDK).
Do not add frameworks or dependencies without asking (see below).

## Commands (run from repo root; identical on every OS)

```
uv sync                         # install/update deps from uv.lock
uv run python -m app            # dev server, http://127.0.0.1:8000 (reload in development)
uv run pytest                   # all tests;  uv run pytest tests/unit -k presence
uv run ruff check .             # lint        (uv run ruff check --fix .)
uv run ruff format .            # format      (--check in CI)
```
Wrappers: `scripts/{setup,run,test}.sh` (macOS/Linux) and `scripts/{setup,run,test}.ps1` (Windows).
Before saying work is done, run `uv run ruff check . && uv run ruff format --check . && uv run pytest`.

## Coding conventions

Detailed rules in `.claude/rules/` — coding-standards, testing, security, cross-platform, git-workflow.
Short version: type hints everywhere; small functions; `logging.getLogger(__name__)`, never `print` in app code;
raise `HardwareUnavailableError` (never fabricate readings); `pathlib.Path` for paths; UTC-aware datetimes
in storage/API, Europe/Vienna only for display; routes stay thin, logic goes in `services/`.

## Hardware rules (critical)

1. Do **not** invent PSoC™ Edge E84 / Live Lab capabilities, APIs, protocols or readings. Unverified facts go in
   `docs/hardware-integration.md` under "Open questions", not into code.
2. All hardware access goes through `SensorAdapter` (`app/hardware/base.py`). No other package imports board code.
3. Every reading carries `source`: `simulated` or `hardware`. Never label simulated data as hardware, in code, UI or demo.
4. No data → raise `HardwareUnavailableError` → room becomes `unknown`. Never default to "free".
5. Everything must be testable without the board (simulator / fake adapters).

## API contract rules

- Models in `app/models/schemas.py` + routes under `/api/v1` are shared by all four members.
- Adding an optional field or new endpoint: OK, update `docs/api-contracts.md` in the same PR.
- Renaming/removing/retyping a field or changing an endpoint's meaning: **ask the team first** (breaking change).

## Security

Never commit `.env`, API keys, tokens or personal config. Secrets come from env vars only.
Each member uses their **own** Claude/Anthropic account; never share credentials or session files.
Validate all input with Pydantic; frontend renders with `textContent`, never `innerHTML` with user/API data.
The ingest endpoint requires `X-Ingest-Token` (compared with `secrets.compare_digest`).

## Team ownership (avoid editing others' areas at the same time)

| Area | Branch | Owner | Main files |
|---|---|---|---|
| Backend API + integration lead | `feature/backend-api` | Member 1 (macOS) | `app/api/`, `app/services/`, `app/models/` |
| Frontend | `feature/frontend` | Member 2 (Windows) | `app/templates/`, `app/static/` |
| AI assistant | `feature/ai-assistant` | Member 3 (Windows) | `app/ai/` |
| Hardware integration | `feature/hardware-integration` | Member 4 (Linux) | `app/hardware/`, `scripts/send_reading.py`, bridge |

Shared files (`schemas.py`, `main.py`, `pyproject.toml`, `uv.lock`, `CLAUDE.md`, CI) — change only after telling the team.

## What Claude may do without asking

- Edit files inside the current member's area; add/update tests; fix lint; update the matching docs.

## What Claude must ask before doing

- Changing shared contracts (`schemas.py`, API routes/fields), `main.py` wiring, CI, or `CLAUDE.md`/rules.
- Adding/removing dependencies (`uv add` / `uv remove` changes `pyproject.toml` and `uv.lock` for everyone).
- Deleting files, renaming modules, large refactors, changing the database schema.
- Any git operation that rewrites history or touches `main` (`push --force`, `reset --hard`, committing to `main`).
- Anything involving real credentials or the physical/remote hardware.

## Not breaking teammates

Work on your feature branch; `git pull origin main` (merge or rebase) at least every few hours; keep PRs small;
run the full test suite before pushing; never claim tests passed unless they were run in this session.
If an interface you need doesn't exist yet, code against the existing interface plus a fake, and say so in the PR.

## Skills

`/feature` implement a feature · `/review` review code (read-only) · `/testing` run and report tests ·
`/integration` check that branches fit together. See `.claude/skills/*/SKILL.md`.
