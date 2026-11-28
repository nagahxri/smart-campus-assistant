# Smart Campus Room Assistant

> A room is booked, but nobody is inside. A student looking for a place to work needs to know
> whether it is actually free.

Hackathon prototype (48 h, team of four) for the **Smart Campus Room Assistant** challenge.
It combines **room bookings** with **presence data from the Infineon PSoC™ Edge E84** (via Infineon
Live Lab, or clearly labelled simulated signals). That lets it find **genuinely free rooms** and
detect **ghost bookings** (rooms that are booked but empty). Users ask an assistant in plain language.

| Status | Meaning |
|---|---|
| `free` | not booked, nobody detected |
| `occupied` | presence detected |
| `ghost_booking` | booked, but nobody detected |
| `unknown` | no usable sensor data. We never guess "free" |

Every sensor reading is tagged `simulated`, `simulated_board` or `hardware`, and the UI always shows which one is in use.

**Room board (simulated, Velxio).** Without Live Lab access, our room board is a **simulated Seeed XIAO
ESP32-S3 Sense** in the [Velxio](https://velxio.dev) browser simulator (`firmware/velxio_room_board/`). The room logic
runs on the board itself. It reads a presence input (a button or potentiometer, clearly labelled as a simulated sensor),
counts down the grace period after a booking starts, checks people in or releases the booking as a ghost booking,
and shows the state on a NeoPixel and an OLED. It talks to the backend through a Cloudflare quick tunnel; the
backend only stores and serves data. Its readings are labelled `simulated_board` and the UI shows
"Simulated board (Velxio)". How to run it: [docs/velxio-board.md](docs/velxio-board.md).

## Quick start

Prerequisites: **Git** and **uv**. uv installs Python 3.12 for you. See [docs/onboarding.md](docs/onboarding.md) for install commands.

**macOS / Linux**
```bash
git clone <REPO_URL> smart-campus-assistant
cd smart-campus-assistant
./scripts/setup.sh      # installs Python 3.12 + deps, creates .env, runs lint + tests
./scripts/run.sh        # http://127.0.0.1:8000
```

**Windows 11 (PowerShell)**
```powershell
git clone <REPO_URL> smart-campus-assistant
cd smart-campus-assistant
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\run.ps1
```

Open http://127.0.0.1:8000. You should see five rooms (three in use, one free, one reserved but empty) and a yellow **"Simulated sensor data"** badge. Occupancy counts are sample data.
Health check: http://127.0.0.1:8000/health. Interactive API docs: http://127.0.0.1:8000/docs.

## Everyday commands (same on every OS)

| Task | Command |
|---|---|
| Install / update dependencies | `uv sync` |
| Run the app | `uv run python -m app` |
| Run all tests | `uv run pytest` |
| Lint / auto-fix | `uv run ruff check .` / `uv run ruff check --fix .` |
| Format | `uv run ruff format .` |
| All CI checks | `./scripts/test.sh` or `.\scripts\test.ps1` |
| Add a dependency (announce it first!) | `uv add <package>` → commit `pyproject.toml` + `uv.lock` |
| Send a test hardware reading (`SENSOR_MODE=ingest`) | `uv run python scripts/send_reading.py STUR02 0.0` |

## Technology stack

| Technology | Why we use it |
|---|---|
| **Python 3.12** | One language for the whole team; pinned in `.python-version` |
| **FastAPI** + Uvicorn | Small, fast web API with automatic validation and `/docs` |
| **Jinja2** + plain HTML/CSS/JS | A UI with no build step and no node_modules, so nothing extra to install on four laptops |
| **SQLite** (stdlib `sqlite3`) | Zero-setup database file for rooms and bookings; no ORM to learn |
| **pydantic-settings** | Configuration from environment variables / `.env` |
| **tzdata** | Europe/Vienna time zone support on Windows |
| **uv** | Installs Python and dependencies quickly, identically on every OS, with a lockfile (`uv.lock`) |
| **pytest** + **httpx2** | Unit and HTTP integration tests (FastAPI `TestClient`) |
| **Ruff** | Linting and formatting in one fast tool |
| **GitHub Actions** | CI on Ubuntu, Windows and macOS |
| **Claude Code** | Shared AI-assisted development config in `CLAUDE.md` and `.claude/` |
| **Ollama** (optional) | Free, local LLM answers when `AI_PROVIDER=ollama`; no API key, works offline |
| **PSoC™ Edge E84 / Live Lab** | The presence signal behind the room status (see [hardware docs](docs/hardware-integration.md)) |
| **Docker** (optional) | `docker/Dockerfile`, in case we need to deploy for the demo |

## Repository layout

```
app/            FastAPI app: api/ (routes) · services/ (logic, SQLite) · hardware/ (sensor adapters)
                ai/ (assistants) · models/ (shared schemas) · core/ (config, logging) · templates/ · static/
tests/          unit/ · integration/ · test_health.py
scripts/        setup / run / test for bash (.sh) and PowerShell (.ps1), send_reading.py
firmware/       velxio_room_board/: Arduino sketch for the simulated XIAO ESP32-S3 Sense room board
docs/           architecture, onboarding, team workflow, API contracts, hardware, timeline, demo, testing
.claude/        shared Claude Code rules and skills (/feature /review /testing /integration)
.github/        CI workflow, PR and issue templates
docker/         optional Dockerfile
```

## Documentation

- [Onboarding: set up your laptop](docs/onboarding.md)
- [Architecture](docs/architecture.md) · [API contracts](docs/api-contracts.md)
- [Team workflow & roles](docs/team-workflow.md) · [Contributing](CONTRIBUTING.md)
- [Hardware integration (PSoC™ Edge E84 / Live Lab)](docs/hardware-integration.md) · [Room board demo (Velxio)](docs/velxio-board.md)
- [48-hour timeline](docs/hackathon-timeline.md) · [Demo script](docs/demo-script.md) · [Testing](docs/testing.md)
- [Decisions](docs/decisions/)

## Configuration

Copy `.env.example` to `.env` (the setup scripts do this). Important switches:
`SENSOR_MODE=simulated|ingest`, `SENSOR_FALLBACK_TO_SIMULATION`, `INGEST_TOKEN`, `AI_PROVIDER=rule_based|ollama`.
**Never commit `.env`.**
