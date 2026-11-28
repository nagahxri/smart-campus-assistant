# Architecture

One Python process (FastAPI) serves the web page, the JSON API and the hardware ingest endpoint.
No microservices, no message broker, no frontend build. Optimised for a reliable 48-hour demo.

```mermaid
flowchart LR
    U[Student / staff<br>browser] -->|GET / , fetch /api/v1| API
    subgraph App["FastAPI app (app/)"]
        API[api/ routes<br>thin] --> SVC[services/rooms.py<br>RoomService + classify]
        API --> AI[ai/ Assistant<br>rule_based or ollama]
        AI --> SVC
        SVC --> REPO[services/repository.py<br>SQLite: rooms, bookings]
        SVC --> HW[hardware/ SensorAdapter]
        HW --> SIM[SimulatedSensorAdapter<br>source=simulated]
        HW --> ING[IngestSensorAdapter<br>source=hardware]
    end
    BR[Hardware bridge<br>to be built once Live Lab<br>output is known] -->|POST /api/v1/sensors/readings<br>X-Ingest-Token| API
    BOARD[PSoC Edge E84<br>Infineon Live Lab] -.->|mechanism TBD| BR
```

## Request flow: "Where can I study right now?"

1. `app.js` sends `POST /api/v1/assistant/ask {"question": ...}`.
2. `api/assistant.py` calls `RoomService.list_statuses()`.
3. For each room: `RoomRepository.current_booking()` (SQLite) + `SensorAdapter.read(room, presence)`.
4. `classify()` turns booking + presence into `free | occupied | ghost_booking | unknown`.
   Missing or stale sensor data gives `unknown`, never `free`.
5. The `Assistant` turns statuses into an answer plus recommendations, listing which data sources were used.
6. The UI shows the answer and the data source (`simulated` / `hardware`).

## Modules and ownership

| Module | Responsibility | Depends on | Owner |
|---|---|---|---|
| `app/core/` | `Settings` from env/.env, logging | — | shared |
| `app/models/schemas.py` | Pydantic models = API contract | — | shared (announce changes) |
| `app/services/repository.py` | SQLite schema, demo seed, queries | models | Member 1 |
| `app/services/rooms.py` | Status logic (`classify`, `RoomService`) | repository, hardware.base | Member 1 |
| `app/api/` | HTTP routes, status codes | services, ai.base, hardware.base | Member 1 |
| `app/templates/`, `app/static/` | Web UI | `/api/v1` only | Member 2 |
| `app/ai/` | `Assistant` interface + implementations | models | Member 3 |
| `app/hardware/` | `SensorAdapter` interface + adapters | models | Member 4 |
| `app/main.py` | `create_app()` wiring | everything | shared |

**Isolation rules:** the hardware and AI packages are only reached through `SensorAdapter` and
`Assistant`. Routes never import `simulated.py`/`ingest.py` directly except via `find_adapter()` for
mode-specific endpoints. Swapping data source or AI provider only touches the matching `factory.py`
and `.env`.

## Key design decisions

- **App factory (`create_app(settings)`)**: tests build isolated apps with temp databases; importing
  modules has no side effects. Run with `uvicorn app.main:create_app --factory` (wrapped by `python -m app`).
- **Push-based hardware ingest**: we don't yet know how data leaves Live Lab, so any bridge
  (serial reader, log parser, script) can POST readings. See [hardware-integration.md](hardware-integration.md).
- **Honest data labelling**: `DataSource` on every reading, shown in UI and assistant answers.
- **Offline default AI**: `RuleBasedAssistant` works with no key/network; a local Ollama model is
  optional (`AI_PROVIDER=ollama`, no key, no cloud), and the app falls back to the rule-based answer
  if Ollama is down, slow, or contradicts the room data.
- **Times**: stored/compared in UTC, shown in Europe/Vienna.
- **SQLite with stdlib**: no ORM; DB file in `data/` (git-ignored), recreated and seeded at startup.

Decision records live in [decisions/](decisions/).

## Configuration

All configuration is via environment variables (`.env`, see `.env.example`), loaded by
`app/core/config.py`. Tests ignore `.env` and use explicit `Settings`.

## Extending

- **New data source**: subclass `SensorAdapter`, add a `SENSOR_MODE` value and branch in `hardware/factory.py`,
  add tests with a fake. No other changes needed.
- **New sensor type** (e.g. once a second Live Lab signal is confirmed): add to `SensorType`, announce it as a
  contract change, update `classify()` if it affects status.
- **New AI provider**: subclass `Assistant`, branch in `ai/factory.py`.
- **Real booking data**: replace `RoomRepository` methods. The rest of the code uses only its methods.
