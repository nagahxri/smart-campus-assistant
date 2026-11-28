# Testing

## Run tests

| What | Command (same on every OS) |
|---|---|
| Everything CI runs | `./scripts/test.sh` · Windows: `.\scripts\test.ps1` |
| All tests | `uv run pytest` |
| Only unit / integration | `uv run pytest tests/unit` · `uv run pytest tests/integration` |
| One file / by name | `uv run pytest tests/unit/test_room_status.py` · `uv run pytest -k ghost` |
| Stop at first failure, verbose | `uv run pytest -x -v` |
| Lint / format check | `uv run ruff check .` · `uv run ruff format --check .` |

Expected: all tests pass, none skipped (no optional extras needed).
The count grows as we add tests; what matters is **0 failed**.

## Layout

| Path | Tests |
|---|---|
| `tests/test_health.py` | `/health`, root page renders and shows the simulated-data badge, static files |
| `tests/unit/test_room_status.py` | `classify()`: ghost booking, free, occupied, unknown-without-data |
| `tests/unit/test_simulated_adapter.py` | simulated readings are labelled `simulated`, clamping, unknown room raises |
| `tests/unit/test_hardware_abstraction.py` | factory modes, ingest without data raises, stale data rejected, fallback keeps label |
| `tests/unit/test_rule_based_assistant.py` | named rooms, unknown rooms, in-use list, ghost bookings, capacity/equipment/room-type filters |
| `tests/unit/test_room_facts.py` | inventory → features, question requirements, room references |
| `tests/unit/test_ollama_assistant.py` | Ollama adapter: no booking titles sent, consistency checks, fallbacks (fake HTTP, no network) |
| `tests/unit/test_ai_factory.py` / `test_settings.py` | assistant selection and Ollama settings |
| `tests/integration/test_rooms_api.py` | rooms API, simulator control, ingest auth, hardware readings drive status |
| `tests/integration/test_assistant_api.py` | ask endpoint end to end, validation |
| `tests/unit/test_booking_service.py` | booking rules: taken/available/ghosted, overlaps, cancel, SQL-injection input, old-DB upgrade |
| `tests/integration/test_bookings_api.py` | booking endpoints, 409 on conflict, bookings feed room occupancy, validation |

Fixtures (`tests/conftest.py`): `client` (simulated mode), `ingest_client` (ingest mode, no bridge),
`make_settings(tmp_path, **overrides)`. Every app gets a temporary DB and ignores your `.env`.

## Writing tests

- Unit-test logic directly (`classify`, adapters, assistants). Integration-test HTTP via `client`.
- No hardware, no network, no API keys. Use the simulator or a tiny fake class.
- Hardware-in-the-loop tests: mark `@pytest.mark.hardware` and add `-m "not hardware"` to CI if you create any.
- Name tests after the behaviour: `test_stale_ingested_reading_is_rejected`.

## Manual test checklist (before each integration point and before the demo)

- [ ] `./scripts/test.sh` / `.\scripts\test.ps1` green locally; CI green on all three OSes
- [ ] App starts; http://127.0.0.1:8000/health → `"status":"ok"`, expected `sensor_mode` and `assistant`
- [ ] Root page shows all rooms; badge correctly says **Simulated** or **Hardware**
- [ ] Simulated mode: STUR02 = Reserved / Not in use, STUR01 = Free, LECH31 = In use
- [ ] Ask "Where can I study right now?" → Study Room 1 is recommended; "Any ghost bookings?" → STUR02
- [ ] `PUT /api/v1/simulator/rooms/STUR02/presence {"value":1}` (via /docs) → STUR02 turns Occupied
- [ ] Ingest mode with no bridge → rooms show Unknown; the assistant says it lacks data
- [ ] `send_reading.py STUR02 0.0` → STUR02 Ghost booking with source `hardware`; wrong token → 401
- [ ] Stop the bridge > `SENSOR_STALE_AFTER_SECONDS` → room goes back to Unknown
- [ ] Real board signal reaches the app (once integrated), and the UI shows `hardware`
- [ ] Tested on at least one Windows laptop and one macOS/Linux laptop
- [ ] Demo fallbacks work (see demo-script.md)
