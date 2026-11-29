"""Room and booking storage in SQLite (stdlib `sqlite3`, no ORM).

Times are stored as UTC ISO-8601 strings and converted to Europe/Vienna only
for display.
"""

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.models.schemas import Booking, Room
from app.services.room_catalog import RETIRED_DEMO_ROOM_IDS, SAMPLE_ROOMS

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    building TEXT NOT NULL,
    floor INTEGER NOT NULL,
    capacity INTEGER NOT NULL
);
-- One row per reservation. A room's state (available / taken / ghosted) is
-- NOT stored on the room: it is derived from the bookings that overlap the
-- time you ask about (see app/services/bookings.py and docs/booking.md).
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id TEXT NOT NULL REFERENCES rooms(id),
    title TEXT NOT NULL,
    start_utc TEXT NOT NULL,              -- UTC ISO-8601, inclusive
    end_utc TEXT NOT NULL,                -- UTC ISO-8601, exclusive
    is_demo INTEGER NOT NULL DEFAULT 0,
    booked_by TEXT,                       -- who booked it (free text, no login yet)
    status TEXT NOT NULL DEFAULT 'active' -- active | cancelled | ghosted
        CHECK (status IN ('active', 'cancelled', 'ghosted')),
    created_utc TEXT,                     -- when the booking was made
    belongings_detected_utc TEXT,         -- room board: object left after the end
    belongings_cleared_utc TEXT           -- room board: that object is gone again
);
"""

# Columns added after the first release. Databases created by an older version
# of the app (data/campus.db on your laptop) are upgraded in place on startup,
# so nobody has to delete their database. {column name: full ALTER statement}
BOOKING_COLUMNS_ADDED_LATER = {
    "booked_by": "ALTER TABLE bookings ADD COLUMN booked_by TEXT",
    "status": (
        "ALTER TABLE bookings ADD COLUMN status TEXT NOT NULL DEFAULT 'active' "
        "CHECK (status IN ('active', 'cancelled', 'ghosted'))"
    ),
    "created_utc": "ALTER TABLE bookings ADD COLUMN created_utc TEXT",
    "belongings_detected_utc": "ALTER TABLE bookings ADD COLUMN belongings_detected_utc TEXT",
    "belongings_cleared_utc": "ALTER TABLE bookings ADD COLUMN belongings_cleared_utc TEXT",
}

# Speeds up the "is this room free between X and Y?" query.
BOOKING_INDEX = (
    "CREATE INDEX IF NOT EXISTS idx_bookings_room_status_time "
    "ON bookings (room_id, status, start_utc, end_utc)"
)

DEMO_ROOMS = [
    Room(
        id=sample.id,
        name=sample.name,
        building="Main",
        floor=1,
        capacity=sample.capacity,
        room_type=sample.room_type,
    )
    for sample in SAMPLE_ROOMS
]


class RoomRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            # Older databases: add any booking columns they are missing.
            existing = {row["name"] for row in conn.execute("PRAGMA table_info(bookings)")}
            for column, alter_statement in BOOKING_COLUMNS_ADDED_LATER.items():
                if column not in existing:
                    conn.execute(alter_statement)
            conn.execute(BOOKING_INDEX)

    def seed_demo_data(self, refresh_bookings: bool = False) -> None:
        """Insert the rooms if missing. Real bookings (is_demo = 0) are never touched.

        Fake demo bookings (is_demo = 1) from an earlier start are always removed.
        Only with refresh_bookings=True (DEMO_SEED_BOOKINGS=true) are new ones
        created around the current time, for the ghost-booking demo."""
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM bookings WHERE room_id IN (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                RETIRED_DEMO_ROOM_IDS,
            )
            conn.execute(
                "DELETE FROM rooms WHERE id IN (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                RETIRED_DEMO_ROOM_IDS,
            )
            conn.executemany(
                "INSERT OR IGNORE INTO rooms (id, name, building, floor, capacity) "
                "VALUES (?, ?, ?, ?, ?)",
                [(r.id, r.name, r.building, r.floor, r.capacity) for r in DEMO_ROOMS],
            )
            removed = conn.execute("DELETE FROM bookings WHERE is_demo = 1").rowcount
            if removed and not refresh_bookings:
                logger.info("Removed %s fake demo bookings (DEMO_SEED_BOOKINGS is off)", removed)
            if refresh_bookings:
                logger.warning("DEMO_SEED_BOOKINGS is on: adding fake demo bookings around now")
                now = datetime.now(UTC)
                demo = [
                    (
                        sample.id,
                        sample.booking_title,
                        now - timedelta(minutes=5),
                        now + timedelta(hours=1),
                    )
                    for sample in SAMPLE_ROOMS
                    if sample.booked and sample.booking_title
                ]
                conn.executemany(
                    "INSERT INTO bookings (room_id, title, start_utc, end_utc, is_demo) "
                    "VALUES (?, ?, ?, ?, 1)",
                    [
                        (room_id, title, start.isoformat(), end.isoformat())
                        for room_id, title, start, end in demo
                    ],
                )

    def list_rooms(self) -> list[Room]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM rooms ORDER BY id").fetchall()
        return [Room(**dict(row)) for row in rows]

    def get_room(self, room_id: str) -> Room | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
        return Room(**dict(row)) if row else None

    def current_booking(self, room_id: str, at: datetime | None = None) -> Booking | None:
        at_iso = (at or datetime.now(UTC)).isoformat()
        with self._connect() as conn:
            row = conn.execute(
                # Cancelled and ghosted bookings no longer count as the room's booking.
                "SELECT room_id, title, start_utc, end_utc FROM bookings "
                "WHERE room_id = ? AND status = 'active' AND start_utc <= ? AND end_utc > ? "
                "ORDER BY start_utc LIMIT 1",
                (room_id, at_iso, at_iso),
            ).fetchone()
        if row is None:
            return None
        return Booking(
            room_id=row["room_id"],
            title=row["title"],
            start=datetime.fromisoformat(row["start_utc"]),
            end=datetime.fromisoformat(row["end_utc"]),
        )

    def open_belongings(self, room_id: str) -> tuple[Booking, datetime] | None:
        """The latest booking whose belongings the room board reported and has not cleared."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT room_id, title, start_utc, end_utc, belongings_detected_utc "
                "FROM bookings WHERE room_id = ? AND belongings_detected_utc IS NOT NULL "
                "AND belongings_cleared_utc IS NULL "
                "ORDER BY belongings_detected_utc DESC LIMIT 1",
                (room_id,),
            ).fetchone()
        if row is None:
            return None
        booking = Booking(
            room_id=row["room_id"],
            title=row["title"],
            start=datetime.fromisoformat(row["start_utc"]),
            end=datetime.fromisoformat(row["end_utc"]),
        )
        return booking, datetime.fromisoformat(row["belongings_detected_utc"])

    def latest_ended_booking(self, room_id: str, at: datetime | None = None) -> Booking | None:
        """The most recent active booking that has already finished. Does not change the row."""
        at_iso = (at or datetime.now(UTC)).isoformat()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT room_id, title, start_utc, end_utc FROM bookings "
                "WHERE room_id = ? AND status = 'active' AND end_utc <= ? "
                "ORDER BY end_utc DESC LIMIT 1",
                (room_id, at_iso),
            ).fetchone()
        if row is None:
            return None
        return Booking(
            room_id=row["room_id"],
            title=row["title"],
            start=datetime.fromisoformat(row["start_utc"]),
            end=datetime.fromisoformat(row["end_utc"]),
        )
