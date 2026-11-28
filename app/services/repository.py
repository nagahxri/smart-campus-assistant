"""Room and booking storage in SQLite (stdlib `sqlite3`, no ORM).

Times are stored as UTC ISO-8601 strings and converted to Europe/Vienna only
for display.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.models.schemas import Booking, Room
from app.services.room_catalog import RETIRED_DEMO_ROOM_IDS, SAMPLE_ROOMS

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    building TEXT NOT NULL,
    floor INTEGER NOT NULL,
    capacity INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id TEXT NOT NULL REFERENCES rooms(id),
    title TEXT NOT NULL,
    start_utc TEXT NOT NULL,
    end_utc TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0
);
"""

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

    def seed_demo_data(self, refresh_bookings: bool = True) -> None:
        """Insert demo rooms if missing; optionally re-create demo bookings
        around the current time so the demo scenario always works."""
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
            if refresh_bookings:
                now = datetime.now(UTC)
                conn.execute("DELETE FROM bookings WHERE is_demo = 1")
                demo = [
                    (
                        sample.id,
                        sample.booking_title,
                        now - timedelta(minutes=20),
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
                "SELECT room_id, title, start_utc, end_utc FROM bookings "
                "WHERE room_id = ? AND start_utc <= ? AND end_utc > ? "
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
