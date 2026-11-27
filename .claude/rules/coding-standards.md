# Coding standards (Python)

## Style
- Ruff is the source of truth: `uv run ruff check .` and `uv run ruff format .` (line length 100).
- Python 3.12 syntax: `list[str]`, `X | None`, `StrEnum`, PEP 695 generics where helpful.
- Type hints on all function signatures. Pydantic models for anything crossing an API boundary.
- Prefer simple functions and plain classes over clever abstractions. No metaprogramming.
- Keep route handlers thin: validate input → call a service → return a model.

## Naming
- Modules/functions/variables: `snake_case`. Classes: `PascalCase`. Constants: `UPPER_SNAKE_CASE`.
- Adapters end in `Adapter` (`SimulatedSensorAdapter`), assistants in `Assistant`, services in `Service`.
- API paths: lowercase, plural nouns, under `/api/v1` (`/api/v1/rooms/{room_id}`).
- JSON fields: `snake_case`, matching the Pydantic field names.
- Branches: `feature/<area>-<short-desc>`, `fix/<short-desc>`.

## Error handling
- Expected failures raise specific exceptions (`HardwareUnavailableError`), handled where a decision is made.
- Routes convert errors to HTTP status codes with `HTTPException`: 404 unknown resource, 409 wrong mode,
  401 bad token, 422 validation (automatic), 503 data source unavailable.
- Never swallow exceptions silently. Never use bare `except:`. Broad `except Exception` only at
  integration boundaries (e.g. optional SDK startup), always logged.
- Never fabricate data to hide an error. Missing sensor data → `unknown`.

## Logging
- `logger = logging.getLogger(__name__)` at module top. No `print()` in `app/`.
- `INFO` for state changes (startup, mode switches), `WARNING` for degraded operation (fallbacks),
  `ERROR` for failures needing attention. Use `%s` args, not f-strings, in log calls.
- Never log secrets, tokens, API keys or full request bodies containing them.

## Structure
- Business logic in `app/services/`, hardware in `app/hardware/`, AI in `app/ai/`.
- New data source = new `SensorAdapter` subclass + a branch in `hardware/factory.py`. Nothing else changes.
- New AI provider = new `Assistant` subclass + a branch in `ai/factory.py`.
