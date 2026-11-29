# Room booking

Users can book a room for a time slot, see which rooms are available, and cancel their bookings.
Code: `app/services/bookings.py` (rules + SQL), `app/api/bookings.py` (HTTP), models in
`app/models/schemas.py`, tests in `tests/unit/test_booking_service.py` and
`tests/integration/test_bookings_api.py`.

## Database (SQLite, `data/campus.db`)

Bookings live in the existing `bookings` table, which now has three more columns:

| Column | Meaning |
|---|---|
| `id`, `room_id`, `title` | as before |
| `start_utc`, `end_utc` | UTC ISO-8601 strings. A booking covers `[start, end)`: the end minute is free again |
| `booked_by` | who booked (free text; there is no login yet) |
| `status` | `active` · `cancelled` · `ghosted` (enforced by a `CHECK` constraint) |
| `created_utc` | when the booking was made |

Existing databases on your laptop are upgraded automatically on startup (missing columns are added,
existing bookings become `active`). Nothing to delete.

## Real bookings vs. demo bookings

By default (`DEMO_SEED_BOOKINGS=false`) the database only contains what people actually do:
every booking made in the UI or API is stored in `data/campus.db` and survives restarts and
auto-reloads; cancelling keeps the row with `status = 'cancelled'`. A room is taken exactly when
a stored `active` booking overlaps the time you ask about.

`DEMO_SEED_BOOKINGS=true` additionally creates **fake** bookings around "now" on every start
(`is_demo = 1`: every room marked `booked` in `app/services/room_catalog.py`, from 5 min ago
to 1 h from now) for the ghost-booking demo.
Switching it back off removes those fake rows on the next start; real bookings (`is_demo = 0`)
are never deleted. Tests turn it on in `tests/conftest.py`.

## Room states

A room's state is **not stored**. It is computed for the time window you ask about, from the bookings
that overlap that window:

| State | Rule | Can it be booked? |
|---|---|---|
| `taken` | an `active` booking overlaps the window | **No** (409) |
| `ghosted` | no `active` booking, but a `ghosted` one overlaps | Yes (the slot was released) |
| `available` | nothing overlaps | Yes |

Overlap: `existing.start < requested.end AND existing.end > requested.start`.
So 10:00–11:00 and 11:00–12:00 don't clash.

Room state (`available`/`taken`/`ghosted`) is about **bookings**. Who is in the room
(`live_occupancy`: `occupied`/`free`/`uncertain`) comes only from the presence reading.
A new booking shows the room as booked. It does not mark it occupied.

## User request → database query

Every request maps to one fixed, parameterised SQL statement. User values are passed separately
(`:room_id`, `:start`, ...), never pasted into the SQL text, so no SQL injection is possible.

| User request | Endpoint | SQL (constant in `bookings.py`) |
|---|---|---|
| "Which rooms are free from 14:00 to 15:00 with ≥ 20 seats?" | `GET /api/v1/bookings/availability?start=…&end=…&min_capacity=20&state=available` | `SQL_AVAILABILITY` |
| "Book STUR01 from 14:00 to 15:00" | `POST /api/v1/bookings` | `SQL_ROOM_EXISTS` → `SQL_FIND_CONFLICT` → `SQL_INSERT_BOOKING`, in one `BEGIN IMMEDIATE` transaction |
| "Show my bookings" | `GET /api/v1/bookings?booked_by=lena` | `SQL_LIST_BOOKINGS` |
| "Show booking 7" | `GET /api/v1/bookings/7` | `SQL_GET_BOOKING` |
| "Cancel booking 7" | `DELETE /api/v1/bookings/7` | `SQL_CANCEL_BOOKING` (status → `cancelled`; the row is kept) |

`BEGIN IMMEDIATE` locks the database before the conflict check, so two people booking the same slot at the
same moment can't both succeed: the second one gets a 409.

Plain-language requests ("book me a quiet room for an hour") are **not** turned into SQL. If the assistant
should book rooms, it should call these service methods. It should never generate SQL text itself.

## No-show flag (does not release the room)

If an active booking has started and the presence reading stays below `PRESENCE_THRESHOLD` for
longer than `NO_SHOW_GRACE_MINUTES` (default 20), the room card says the room is booked but appears
unused (`possible_no_show: true`). The booking stays `active` and still blocks the slot.
The backend never releases a booking by itself; only the room board does (next section).

No usable sensor reading (missing or stale) is occupancy `uncertain`. That never flags a no-show
and never marks the room free. The presence reading is binary. There is no sound sensor, so
quiet is not treated as empty. Demo bookings start 5 minutes ago, inside the grace period.

## Room board: ghost release and left belongings

The room board (`firmware/velxio_roma`, a simulated ESP32 DevKit V1 in Velxio) makes these decisions
with its own sensors. The backend checks the request makes sense and records it.

| Board rule | Sensor | Call | Backend check |
|---|---|---|---|
| Booking running, **no motion for 20 min** since the start (time the board actually watched) | PIR | `POST /api/v1/bookings/{id}/ghost` | booking `active`, started, not ended, else `409` |
| **1 min after the end**, nobody moving, object closer than `ITEM_DISTANCE_CM` | HC-SR04 | `POST /api/v1/bookings/{id}/belongings` `{"left": true}` | booking ended and not cancelled, else `409` |
| That object is gone again | HC-SR04 | same, `{"left": false}` | same |

- `ghost` sets `status = 'ghosted'`: the booking no longer blocks the room and the slot shows as `ghosted`.
- Belongings are stored on the booking (`belongings_detected_utc`, `belongings_cleared_utc`). While a
  report is open, the room card says **Left belongings** (`RoomStatus.belongings_left`) so security can check.
- Belongings are watched only for the latest **active** booking that ended, and only while no next
  booking is running. A ghosted booking had nobody in it, so it is skipped.
- No HC-SR04 echo or no backend connection: the board decides nothing.
- Both calls need `X-Ingest-Token` and are safe to repeat.

## Booking from the main page

Click any room card on http://127.0.0.1:8000/ to open the booking dialog (`app/templates/index.html`,
`app/static/js/app.js`). Pick a start date + time and an end date + time (in the campus timezone, `TIMEZONE`, even if the
laptop is set to another one), your name and an optional purpose, then **Book**.

- The dialog lists the room's active bookings for the chosen day, so you can see which slots are taken.
- `app.js` converts the chosen campus-local time to UTC and sends a normal `POST /api/v1/bookings`;
  the server's rules (409 on a clash, 422 on bad times, max. 5 h) apply unchanged and their message is shown.
- Your name is remembered in the browser (`localStorage`) for the next booking. It is not a login.
- Bookings can cross midnight: e.g. start 28.11. 23:00, end 29.11. 01:00. Changing the start date
  moves the end date along with it. The 5-hour maximum still applies.

## Calendar view

The main page has two tabs: **Rooms on this floor** (the room cards) and **Calendar**. The choice is kept
in the URL (`/#calendar`), so a reload stays on it.

- Pick a room; the calendar shows the next **7 days from today**, 00:00–24:00 in the campus timezone
  (scrolled to 07:00 at first). Each `active` booking is a light-red block from its start to its end;
  a booking across midnight continues in the next day's column. Past time today is greyed out and a
  blue line marks "now".
- Click a free spot to open the booking dialog pre-filled with that room, day and half hour (1 hour long).
  **Book this room** opens it with the default slot. After booking, the calendar refreshes.
- Data: `GET /api/v1/bookings?room_id=…&status=active`, filtered to the 7-day window in the browser. No new
  endpoint; all booking rules (409 clash, 5-hour maximum) still come from the server.
- The calendar refreshes every 10 s while it's visible (not while the booking dialog is open).

## Not included (yet)

- **No login.** `booked_by` is whatever the client sends, and anyone can cancel any booking. That's fine for
  the demo; real use needs authentication.
- No recurring bookings, no maximum bookings per user. A single booking is limited to **5 hours** (`MAX_BOOKING_HOURS` in
  `app/models/schemas.py`); longer requests get "5 hours is the maximum for one booking session."
