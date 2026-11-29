"""Room booking: users reserve rooms; every user request becomes one SQL query.

How a request travels:

    HTTP request (app/api/bookings.py)
      -> validated Pydantic model (app/models/schemas.py)
      -> a method below fills the named placeholders (:room_id, :start, ...)
         of a FIXED SQL string and runs it against SQLite.

We never paste user text into SQL. The SQL strings below are constants and
sqlite3 sends user values separately, so input like "x'; DROP TABLE rooms;--"
is only ever compared as a value (no SQL injection).

Room states for a time window (full rules in docs/booking.md):
    taken     - an ACTIVE booking overlaps the window  -> cannot be booked
    ghosted   - only a GHOSTED booking overlaps         -> released, can be booked
    available - nothing overlaps                        -> can be booked

Two time ranges overlap when   existing.start < new.end  AND  existing.end > new.start
(bookings are [start, end): one ending at 10:00 doesn't clash with one starting at 10:00).

GHOST RULE: the room BOARD decides (no motion for 20 minutes after the start) and
calls POST /bookings/{id}/ghost. The backend only checks that the booking is
active and running, then records it. LEFT BELONGINGS: the board reports an object
still lying in the room 1 minute after the end (POST /bookings/{id}/belongings).
See docs/booking.md and firmware/velxio_roma/.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.models.schemas import (
    BookingCreate,
    BookingLifecycle,
    BookingOut,
    RoomAvailability,
    RoomState,
)

# Window checked by "is it available?" when the user gives no times: the next hour.
DEFAULT_AVAILABILITY_WINDOW = timedelta(hours=1)


# --- Errors (the API turns these into HTTP status codes) ----------------------


class BookingError(Exception):
    """Base class for booking problems the user can fix."""


class RoomNotFoundError(BookingError):  # -> 404
    def __init__(self, room_id: str) -> None:
        super().__init__(f"Room '{room_id}' not found")


class BookingNotFoundError(BookingError):  # -> 404
    def __init__(self, booking_id: int) -> None:
        super().__init__(f"Booking {booking_id} not found")


class RoomTakenError(BookingError):  # -> 409
    def __init__(self, conflict: BookingOut) -> None:
        self.conflict = conflict
        super().__init__(
            f"Room '{conflict.room_id}' is already booked from "
            f"{conflict.start.isoformat()} to {conflict.end.isoformat()}"
        )


class BookingNotActiveError(BookingError):  # -> 409
    def __init__(self, booking: BookingOut, why: str | None = None) -> None:
        super().__init__(f"Booking {booking.id} {why or f'is already {booking.status}'}")


class InvalidBookingError(BookingError):  # -> 422
    pass


# --- SQL: one constant query per kind of user request -------------------------

# "Does this room exist?"
SQL_ROOM_EXISTS = "SELECT 1 FROM rooms WHERE id = :room_id"

# "Is anything ACTIVE already booked in this room during my slot?"
SQL_FIND_CONFLICT = """
SELECT id, room_id, title, booked_by, start_utc, end_utc, status, created_utc,
       belongings_detected_utc, belongings_cleared_utc
FROM bookings
WHERE room_id = :room_id
  AND status = 'active'
  AND start_utc < :end
  AND end_utc > :start
ORDER BY start_utc
LIMIT 1
"""

# "Book room X from A to B for me."
SQL_INSERT_BOOKING = """
INSERT INTO bookings (room_id, title, booked_by, start_utc, end_utc, status, created_utc)
VALUES (:room_id, :title, :booked_by, :start, :end, 'active', :created)
"""

# "Show me booking N."
SQL_GET_BOOKING = """
SELECT id, room_id, title, booked_by, start_utc, end_utc, status, created_utc,
       belongings_detected_utc, belongings_cleared_utc
FROM bookings
WHERE id = :id
"""

# "Show bookings [for room X] [by user Y] [with status Z]."
# A filter the user leaves out arrives as NULL, and `:x IS NULL OR ...` skips it.
SQL_LIST_BOOKINGS = """
SELECT id, room_id, title, booked_by, start_utc, end_utc, status, created_utc,
       belongings_detected_utc, belongings_cleared_utc
FROM bookings
WHERE (:room_id IS NULL OR room_id = :room_id)
  AND (:booked_by IS NULL OR booked_by = :booked_by)
  AND (:status IS NULL OR status = :status)
ORDER BY start_utc, id
"""

# "Cancel booking N." Only an active booking can be cancelled.
SQL_CANCEL_BOOKING = """
UPDATE bookings SET status = 'cancelled'
WHERE id = :id AND status = 'active'
"""

# "Which rooms are available / taken / ghosted between A and B
#  [with at least N seats] [only state S]?"
# The inner query works out each room's state from the bookings overlapping
# the window: an active booking wins over a ghosted one.
SQL_AVAILABILITY = """
SELECT * FROM (
    SELECT r.id AS room_id,
           r.name AS room_name,
           r.capacity AS capacity,
           CASE
               WHEN EXISTS (SELECT 1 FROM bookings b
                            WHERE b.room_id = r.id AND b.status = 'active'
                              AND b.start_utc < :end AND b.end_utc > :start)
                   THEN 'taken'
               WHEN EXISTS (SELECT 1 FROM bookings b
                            WHERE b.room_id = r.id AND b.status = 'ghosted'
                              AND b.start_utc < :end AND b.end_utc > :start)
                   THEN 'ghosted'
               ELSE 'available'
           END AS state
    FROM rooms r
    WHERE (:min_capacity IS NULL OR r.capacity >= :min_capacity)
)
WHERE (:state IS NULL OR state = :state)
ORDER BY room_id
"""


# Room board: "nobody came, release booking N". Only while it is active and running.
SQL_MARK_GHOSTED = """
UPDATE bookings SET status = 'ghosted'
WHERE id = :id AND status = 'active' AND start_utc <= :now AND end_utc > :now
"""

# Room board: "something is still lying in the room after booking N".
# Keeps the first detection time while the report is still open.
SQL_BELONGINGS_LEFT = """
UPDATE bookings SET belongings_detected_utc = :now, belongings_cleared_utc = NULL
WHERE id = :id AND (belongings_detected_utc IS NULL OR belongings_cleared_utc IS NOT NULL)
"""

# Room board: "the object left after booking N is gone".
SQL_BELONGINGS_CLEARED = """
UPDATE bookings SET belongings_cleared_utc = :now
WHERE id = :id AND belongings_detected_utc IS NOT NULL AND belongings_cleared_utc IS NULL
"""

# "Which active booking is running in room X right now?"
SQL_CURRENT_BOOKING = """
SELECT id, room_id, title, booked_by, start_utc, end_utc, status, created_utc,
       belongings_detected_utc, belongings_cleared_utc
FROM bookings
WHERE room_id = :room_id AND status = 'active' AND start_utc <= :now AND end_utc > :now
ORDER BY start_utc
LIMIT 1
"""

# "Which active booking in room X ended last?" (whose belongings the board checks)
SQL_PREVIOUS_BOOKING = """
SELECT id, room_id, title, booked_by, start_utc, end_utc, status, created_utc,
       belongings_detected_utc, belongings_cleared_utc
FROM bookings
WHERE room_id = :room_id AND status = 'active' AND end_utc <= :now
ORDER BY end_utc DESC, id DESC
LIMIT 1
"""


def _to_db(moment: datetime) -> str:
    """Store every time as a UTC ISO-8601 string. Same format everywhere, so
    comparing two strings in SQL compares the two moments in time."""
    return moment.astimezone(UTC).isoformat()


def _row_to_booking(row: sqlite3.Row) -> BookingOut:
    return BookingOut(
        id=row["id"],
        room_id=row["room_id"],
        title=row["title"],
        booked_by=row["booked_by"],
        start=datetime.fromisoformat(row["start_utc"]),
        end=datetime.fromisoformat(row["end_utc"]),
        status=BookingLifecycle(row["status"]),
        created=_optional_time(row["created_utc"]),
        belongings_detected_at=_optional_time(row["belongings_detected_utc"]),
        belongings_cleared_at=_optional_time(row["belongings_cleared_utc"]),
    )


def _optional_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


class BookingService:
    """Booking logic on top of the same SQLite file as RoomRepository.
    RoomRepository.init_schema() must have run first (create_app does that)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        # isolation_level=None: no hidden transactions. We open one explicitly
        # where it matters (create_booking). timeout: wait up to 5 s for a lock.
        conn = sqlite3.connect(self.db_path, isolation_level=None, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def create_booking(self, request: BookingCreate, now: datetime | None = None) -> BookingOut:
        """Book a room if, and only if, it is not taken during the slot."""
        now = now or datetime.now(UTC)
        if request.end <= now:
            raise InvalidBookingError("A booking must end in the future.")

        params = {
            "room_id": request.room_id,
            "title": request.title,
            "booked_by": request.booked_by,
            "start": _to_db(request.start),
            "end": _to_db(request.end),
            "created": _to_db(now),
        }
        with self._connect() as conn:
            # BEGIN IMMEDIATE takes the database write lock BEFORE we check for
            # conflicts. So if two users book the same slot at the same moment,
            # the second one waits, then sees the first booking and gets a 409.
            conn.execute("BEGIN IMMEDIATE")
            try:
                if conn.execute(SQL_ROOM_EXISTS, params).fetchone() is None:
                    raise RoomNotFoundError(request.room_id)
                conflict = conn.execute(SQL_FIND_CONFLICT, params).fetchone()
                if conflict is not None:
                    raise RoomTakenError(_row_to_booking(conflict))
                booking_id = conn.execute(SQL_INSERT_BOOKING, params).lastrowid
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")  # undo everything if any step failed
                raise
        return self.get_booking(booking_id)

    def get_booking(self, booking_id: int) -> BookingOut:
        with self._connect() as conn:
            row = conn.execute(SQL_GET_BOOKING, {"id": booking_id}).fetchone()
        if row is None:
            raise BookingNotFoundError(booking_id)
        return _row_to_booking(row)

    def list_bookings(
        self,
        room_id: str | None = None,
        booked_by: str | None = None,
        status: BookingLifecycle | None = None,
    ) -> list[BookingOut]:
        params = {"room_id": room_id, "booked_by": booked_by, "status": status}
        with self._connect() as conn:
            rows = conn.execute(SQL_LIST_BOOKINGS, params).fetchall()
        return [_row_to_booking(row) for row in rows]

    def cancel_booking(self, booking_id: int) -> BookingOut:
        """Mark a booking as cancelled (we keep the row as history)."""
        with self._connect() as conn:
            changed = conn.execute(SQL_CANCEL_BOOKING, {"id": booking_id}).rowcount
        booking = self.get_booking(booking_id)  # raises BookingNotFoundError
        if changed == 0:  # it exists, but was not active
            raise BookingNotActiveError(booking)
        return booking

    def mark_ghosted(self, booking_id: int, now: datetime | None = None) -> BookingOut:
        """Release a running booking nobody came to. The room board decides when."""
        now = now or datetime.now(UTC)
        with self._connect() as conn:
            changed = conn.execute(
                SQL_MARK_GHOSTED, {"id": booking_id, "now": _to_db(now)}
            ).rowcount
        booking = self.get_booking(booking_id)  # raises BookingNotFoundError
        if changed == 0:
            raise BookingNotActiveError(booking, _why_not_running(booking, now))
        return booking

    def report_belongings(
        self, booking_id: int, left: bool, now: datetime | None = None
    ) -> BookingOut:
        """Record the board's 'object left' / 'object gone' report for an ended booking.

        Repeating the same report changes nothing, so the board can safely retry."""
        now = now or datetime.now(UTC)
        booking = self.get_booking(booking_id)  # raises BookingNotFoundError
        if booking.status is BookingLifecycle.CANCELLED:
            raise BookingNotActiveError(booking)
        if booking.end > now:
            raise BookingNotActiveError(booking, "has not ended yet")
        sql = SQL_BELONGINGS_LEFT if left else SQL_BELONGINGS_CLEARED
        with self._connect() as conn:
            conn.execute(sql, {"id": booking_id, "now": _to_db(now)})
        return self.get_booking(booking_id)

    def current_booking(self, room_id: str, now: datetime) -> BookingOut | None:
        return self._one(SQL_CURRENT_BOOKING, {"room_id": room_id, "now": _to_db(now)})

    def previous_booking(self, room_id: str, now: datetime) -> BookingOut | None:
        return self._one(SQL_PREVIOUS_BOOKING, {"room_id": room_id, "now": _to_db(now)})

    def room_exists(self, room_id: str) -> bool:
        with self._connect() as conn:
            return conn.execute(SQL_ROOM_EXISTS, {"room_id": room_id}).fetchone() is not None

    def _one(self, sql: str, params: dict[str, str]) -> BookingOut | None:
        with self._connect() as conn:
            row = conn.execute(sql, params).fetchone()
        return _row_to_booking(row) if row else None

    def availability(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
        min_capacity: int | None = None,
        state: RoomState | None = None,
    ) -> list[RoomAvailability]:
        """Every room's state for [start, end). Defaults to the next hour."""
        start = start or datetime.now(UTC)
        end = end or start + DEFAULT_AVAILABILITY_WINDOW
        if end <= start:
            raise InvalidBookingError("end must be after start")

        params = {
            "start": _to_db(start),
            "end": _to_db(end),
            "min_capacity": min_capacity,
            "state": state,
        }
        with self._connect() as conn:
            rows = conn.execute(SQL_AVAILABILITY, params).fetchall()
        return [
            RoomAvailability(
                room_id=row["room_id"],
                room_name=row["room_name"],
                capacity=row["capacity"],
                state=RoomState(row["state"]),
                start=start.astimezone(UTC),
                end=end.astimezone(UTC),
            )
            for row in rows
        ]


def _why_not_running(booking: BookingOut, now: datetime) -> str:
    if booking.status is not BookingLifecycle.ACTIVE:
        return f"is already {booking.status}"
    if booking.start > now:
        return "has not started yet"
    return "has already ended"
