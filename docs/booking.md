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
| `checked_in_utc` | when someone checked in (room board button or presence), else NULL |
| `ghosted_utc` | when the room board released the booking because nobody came, else NULL |

Existing databases on your laptop are upgraded automatically on startup (missing columns are added,
existing bookings become `active`). Nothing to delete.

## Real bookings vs. demo bookings

By default (`DEMO_SEED_BOOKINGS=false`) the database only contains what people actually do:
every booking made in the UI or API is stored in `data/campus.db` and survives restarts and
auto-reloads; cancelling keeps the row with `status = 'cancelled'`. A room is taken exactly when
a stored `active` booking overlaps the time you ask about.

`DEMO_SEED_BOOKINGS=true` additionally creates **fake** bookings around "now" on every start
(`is_demo = 1`: every room marked `booked` in `app/services/room_catalog.py`, from 20 min ago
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

Room state (`available`/`taken`/`ghosted`) is about **bookings**. The existing room *occupancy*
(`free`/`occupied`/`ghost_booking`/`unknown`, `app/services/rooms.py`) also uses the **sensor**. Both are
shown side by side; a booking made through this API immediately counts in the occupancy too.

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

## Ghost rule: decided by the room board

**Rule:** an `active` booking becomes `ghosted` if **nobody is detected in the room within the grace period
after its start** (20 min in real use, 60 s in the demo). A ghosted booking no longer blocks the room: the room
shows `ghosted` and anyone can book it.

**Implemented on the room board** (simulated XIAO ESP32-S3, [velxio-board.md](velxio-board.md)): the board
watches presence, runs the countdown and calls `POST /api/v1/bookings/{id}/ghost`. The backend only records
the decision (`BookingService.mark_ghosted`, `SQL_MARK_GHOSTED`) and refuses it with `409` unless the booking
is active, has started, has not ended and nobody checked in (`POST /api/v1/bookings/{id}/check-in`,
`SQL_CHECK_IN`). The board never releases a booking without fresh data.

The design below for a **server-side** rule (no board) is still NOT implemented. It's kept for reference:

1. **Setting:** `GHOST_GRACE_MINUTES=20` in `Settings` / `.env.example`, so the demo can use e.g. 1 minute.
2. **Evidence of attendance:** record when presence was first seen during a booking, e.g. a new column
   `first_presence_utc`. Whenever a presence reading ≥ `PRESENCE_THRESHOLD` arrives for a room with an active
   booking that has started, set `first_presence_utc` if it is still empty.
3. **The check:** an active booking whose `start_utc + grace ≤ now` with `first_presence_utc IS NULL`
   becomes ghosted:
   `UPDATE bookings SET status = 'ghosted' WHERE status = 'active' AND start_utc <= :cutoff AND first_presence_utc IS NULL AND end_utc > :now`
   (`:cutoff = now − grace`). Run it either lazily, before every availability or booking query (simplest,
   no background job), or from a small periodic task.
4. **No data ≠ nobody there.** If the room had **no usable sensor data** during the grace period
   (`HardwareUnavailableError`, stale, ingest not connected), do **not** ghost the booking. Same principle as
   `unknown` occupancy: never release someone's room because we couldn't see it.
5. **Label the source.** If the decision was based on simulated presence, the UI/demo must say so.
6. **Tests:** fixed `now`, booking started 19 min ago → still active; 21 min ago with no presence → ghosted;
   presence at minute 5 → stays active; no sensor data → stays active.

Open questions for the team: should the person who booked be notified? Can they "check in" manually
(e.g. a button) instead of being detected? Should a ghosted booking come back if they arrive late?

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
