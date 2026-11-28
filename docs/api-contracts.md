# API contracts

The interfaces all four members rely on. Source of truth: `app/models/schemas.py` and `app/api/`.
Live, always-current reference while the app runs: http://127.0.0.1:8000/docs (OpenAPI).

## Change policy

| Change | Allowed? |
|---|---|
| New endpoint, new **optional** field, new enum value consumers can ignore | Yes. Update this file in the same PR. |
| Rename/remove/retype a field, change a path, status code or meaning | **Breaking**: agree in team chat first, update all consumers in the same PR |

All JSON uses `snake_case`. Times are ISO-8601 **UTC** (`2026-11-27T17:31:22Z`); the UI converts to Europe/Vienna.

## Shared types

```jsonc
// SensorReading
{ "room_id": "HS-101", "sensor_type": "presence", "value": 0.0,   // presence: 0 = nobody .. 1 = someone
  "unit": null, "source": "simulated" | "hardware" | "simulated_board",
  "device_id": "simulator", "timestamp": "..." }
// "simulated_board" = the simulated XIAO ESP32-S3 Sense room board in Velxio (docs/velxio-board.md)

// RoomStatus
{ "room": { "id": "LECH31", "name": "Lecture Hall 31", "building": "Main", "floor": 1, "capacity": 50,
            "room_type": "Lecture hall",
            "inventory": [ { "name": "Projector & screen", "quantity": "1" } ] },
  "occupancy": "free" | "occupied" | "ghost_booking" | "unknown",
  "current_booking": { "room_id": "LECH31", "title": "...", "start": "...", "end": "..." } | null,
  "presence": SensorReading | null,
  "data_source": "simulated" | "hardware" | "simulated_board" | null,
  "reason": "",
  "occupancy_count": 32,                       // sample people count, not a sensor reading
  "booking_status": "booked" | "not_booked" | "ended",
  "live_occupancy": "occupied" | "free" | "uncertain",
  "possible_no_show": false,
  "room_status": "in_use" | "reserved_not_in_use" | "free" | "unavailable",
  "occupancy_source": "Camera",                // sample label, not hardware
  "measured_at": "2026-11-28T08:00:00Z",
  "ghost_released_at": "...Z" | null }          // room board released the current slot (no-show)
```

Occupancy rules (`app/services/rooms.py::classify`):
no presence reading → `unknown` (room status `unavailable`); presence ≥ `PRESENCE_THRESHOLD` → `occupied` (`in_use`);
else booked → `ghost_booking` (`reserved_not_in_use`); else → `free`.
`live_occupancy` comes only from the presence reading: no reading → `uncertain` (never `free`);
value ≥ `PRESENCE_THRESHOLD` → `occupied`; otherwise → `free`. A booking does not set it.
`booking_status` is `booked` during an active reservation, `ended` when that reservation is over
and people are still detected, otherwise `not_booked`. `possible_no_show` is true only when a
booking has been empty for longer than `NO_SHOW_GRACE_MINUTES`. The booking row stays `active`.
There is no booking source field. `occupancy_count` and `occupancy_source` are sample display data.

## Endpoints

### `GET /health`
`200 {"status":"ok","version":"0.1.0","environment":"development","sensor_mode":"simulated","assistant":"rule_based","ingest_source":""}`
`ingest_source`: label of ingested readings, `"hardware"` or `"simulated_board"`, `""` when not ingesting.

### `GET /api/v1/rooms`
`200 [RoomStatus, ...]` ordered by room id.

### `GET /api/v1/rooms/{room_id}`
`200 RoomStatus` · `404 {"detail":"Room 'X' not found"}`

### `GET /api/v1/sensors/{room_id}/presence`
`200 SensorReading` · `503` no usable data (hardware down, stale, unknown room)

### `POST /api/v1/sensors/readings` (hardware bridge)
Header `X-Ingest-Token: <INGEST_TOKEN from .env>`. Body:
```json
{ "room_id": "HS-101", "sensor_type": "presence", "value": 1.0,
  "unit": null, "device_id": "psoc-e84-livelab", "timestamp": "2026-11-27T17:31:22Z" }
```
`unit`, `device_id`, `timestamp` are optional (server time is used if `timestamp` is omitted).
`201 SensorReading` (stored with `source` = `INGEST_SOURCE_LABEL`: `"hardware"` by default,
`"simulated_board"` for the Velxio room board) · `401` bad/missing token ·
`409` app not in `SENSOR_MODE=ingest` · `503` `INGEST_TOKEN` not configured · `422` invalid body.

curl (macOS/Linux):
```bash
curl -X POST http://127.0.0.1:8000/api/v1/sensors/readings \
  -H "Content-Type: application/json" -H "X-Ingest-Token: $INGEST_TOKEN" \
  -d '{"room_id":"HS-101","sensor_type":"presence","value":1.0}'
```
PowerShell:
```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/v1/sensors/readings `
  -Headers @{ "X-Ingest-Token" = "<token>" } -ContentType "application/json" `
  -Body '{"room_id":"HS-101","sensor_type":"presence","value":1.0}'
```
Or any OS: `uv run python scripts/send_reading.py HS-101 1.0` (reads token from `.env`).

### `PUT /api/v1/simulator/rooms/{room_id}/presence` (demo control, simulation only)
Body `{"value": 0.0..1.0}` → `200 SensorReading` (`source: "simulated"`) · `409` simulator not active.

### Bookings (`/api/v1/bookings`)
Rules, room states and the request → SQL mapping: [booking.md](booking.md).

```jsonc
// BookingCreate (POST body). Times MUST include an offset (Z or +01:00); end > start; max 5 h
{ "room_id": "STUR01", "booked_by": "lena", "title": "Exam prep",   // title optional
  "start": "2026-11-27T14:00:00+01:00", "end": "2026-11-27T15:00:00+01:00" }

// BookingOut
{ "id": 7, "room_id": "STUR01", "title": "Exam prep", "booked_by": "lena",
  "start": "...Z", "end": "...Z", "status": "active" | "cancelled" | "ghosted", "created": "...Z",
  "checked_in_at": "...Z" | null, "ghosted_at": "...Z" | null }

// RoomAvailability
{ "room_id": "STUR01", "room_name": "Study Room 1", "capacity": 14,
  "state": "available" | "taken" | "ghosted", "start": "...Z", "end": "...Z" }
```

| Endpoint | Result |
|---|---|
| `GET /api/v1/bookings/availability?start=&end=&min_capacity=&state=` | `200 [RoomAvailability]`. Defaults: `start` = now, `end` = start + 1 h · `422` end ≤ start |
| `POST /api/v1/bookings` | `201 BookingOut` · `404` unknown room · `409` room taken in that slot · `422` invalid times / ends in the past |
| `GET /api/v1/bookings?room_id=&booked_by=&status=` | `200 [BookingOut]`, all filters optional |
| `GET /api/v1/bookings/{id}` | `200 BookingOut` · `404` |
| `DELETE /api/v1/bookings/{id}` | `200 BookingOut` (status `cancelled`) · `404` · `409` not active |
| `POST /api/v1/bookings/{id}/check-in` 🔑 | `200 BookingOut` with `checked_in_at` (idempotent: the first time is kept) · `404` · `409` not active / not started / ended |
| `POST /api/v1/bookings/{id}/ghost` 🔑 | `200 BookingOut` (status `ghosted`, room released) · `404` · `409` unless active, started, not ended and not checked in |

🔑 = header `X-Ingest-Token` required (`401` wrong/missing, `503` `INGEST_TOKEN` not set). These are
called by the room board, which **decides**; the backend only records the decision
([velxio-board.md](velxio-board.md)).

### `GET /api/v1/rooms/{room_id}/board?wait=&version=` (room board display, live)
Small, flat JSON for ArduinoJson on the ESP32. `404` unknown room · `422` `wait` > 25.

Long-poll: `wait` (0–25 s, default 0 = answer at once) and `version` (the `version` you last got).
If the current view's `version` differs, the answer comes **at once**; otherwise the request is held until
the room changes (booking created/cancelled, check-in, ghost, presence reading, simulator change; time-based
changes such as a booking starting are re-checked every second) or `wait` runs out, then the unchanged view
is returned.
```jsonc
{ "room_id": "STUR02", "room_name": "Study Room 2",
  "booking_state": "available" | "taken" | "ghosted",        // right now
  "current_booking": { "id": 7, "title": "Group work", "booked_by": "lena",
                       "start": "...Z", "end": "...Z",
                       "start_local": "10:00", "end_local": "11:00" } | null,   // HH:MM campus time
  "next_booking": { ...same shape... } | null,
  "checked_in": false,
  "seconds_since_start": 42 | null,             // board runs its own grace countdown from this
  "seconds_until_ghost_release": 18 | null,     // informational (server GHOST_GRACE_SECONDS)
  "ghost_grace_seconds": 60,
  "server_time": "...Z",
  // backend room status, for the board's monitor
  "occupancy": "free" | "occupied" | "ghost_booking" | "unknown" | null,
  "live_occupancy": "occupied" | "free" | "uncertain" | null,
  "booking_status": "booked" | "not_booked" | "ended" | null,
  "possible_no_show": false,
  "data_source": "simulated" | "hardware" | "simulated_board" | null,
  "status_text": "Booked, nobody here yet",   // ≤ 26 chars, ready to display
  "version": "3f2a9c01b7de" }                  // changes with any field except the clock-driven ones
```

### `POST /api/v1/assistant/ask`
Body `{"question": "Where can I study right now?"}` (1–500 chars) →
```json
{ "answer": "Study Room ... is free right now ...",
  "recommendations": [ { "room_id": "STUR01", "room_name": "Study Room 1",
                         "occupancy": "free", "note": "Not booked and nobody detected." } ],
  "assistant": "rule_based" | "ollama",
  "data_sources": ["simulated"] }
```
`422` empty/too long question.

### `GET /api/v1/lost-found`
Sample reports of a possible unattended item. Not a live camera feed, and the description never names an object.
`staff_notification_status` and `item_collection_status` are independent.
`200` a list, newest `detected_at` first:
```json
{ "id": "lf-stur01", "room_id": "STUR01", "room_name": "Study Room 1",
  "detected_at": "2026-11-28T10:08:00Z",
  "description": "A possible unattended object was noticed in this room.",
  "staff_notification_status": "sent" | "not_sent" | "failed",
  "item_collection_status": "not_collected" | "collected",
  "collected_at": null, "collection_location": null,
  "related_booking_end": "2026-11-28T10:00:00Z" }
```
`related_booking_end`, `collected_at` and `collection_location` are omitted from the meaning of the report when null. The page is `GET /lost-found`.

## Python interfaces

```python
# app/hardware/base.py
class SensorAdapter(ABC):
    name: str
    def read(self, room_id: str, sensor_type: SensorType) -> SensorReading: ...
        # raises HardwareUnavailableError - never fabricates a reading

# app/ai/base.py
class Assistant(ABC):
    name: str
    def answer(self, question: str, rooms: list[RoomStatus]) -> AskResponse: ...
```
