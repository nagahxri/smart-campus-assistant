"""BookingService against a real temporary SQLite file (no HTTP)."""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from app.models.schemas import BookingCreate, BookingLifecycle, RoomState
from app.services.bookings import (
    BookingNotActiveError,
    BookingNotFoundError,
    BookingService,
    InvalidBookingError,
    RoomNotFoundError,
    RoomTakenError,
)
from app.services.repository import RoomRepository

# A fixed "now" keeps the tests deterministic.
NOW = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)


@pytest.fixture
def service(tmp_path) -> BookingService:
    db_path = tmp_path / "test.db"
    repository = RoomRepository(db_path)
    repository.init_schema()
    repository.seed_demo_data(refresh_bookings=False)  # rooms only, no demo bookings
    return BookingService(db_path)


def book(service: BookingService, room_id: str, start_hour: int, end_hour: int, who="lena"):
    request = BookingCreate(
        room_id=room_id,
        booked_by=who,
        start=NOW.replace(hour=start_hour),
        end=NOW.replace(hour=end_hour),
    )
    return service.create_booking(request, now=NOW)


def state_of(service: BookingService, room_id: str, start_hour: int, end_hour: int) -> RoomState:
    rooms = service.availability(NOW.replace(hour=start_hour), NOW.replace(hour=end_hour))
    return next(r.state for r in rooms if r.room_id == room_id)


def test_booking_an_available_room_makes_it_taken(service):
    assert state_of(service, "STUR01", 10, 11) == RoomState.AVAILABLE

    booking = book(service, "STUR01", 10, 11)

    assert booking.status == BookingLifecycle.ACTIVE
    assert booking.booked_by == "lena"
    assert state_of(service, "STUR01", 10, 11) == RoomState.TAKEN


def test_taken_room_cannot_be_booked_for_an_overlapping_slot(service):
    book(service, "STUR01", 10, 12)

    with pytest.raises(RoomTakenError) as excinfo:
        book(service, "STUR01", 11, 13, who="max")

    assert excinfo.value.conflict.booked_by == "lena"


def test_back_to_back_bookings_do_not_clash(service):
    book(service, "STUR01", 10, 11)

    second = book(service, "STUR01", 11, 12, who="max")  # starts exactly when the first ends

    assert second.status == BookingLifecycle.ACTIVE
    assert state_of(service, "STUR01", 12, 13) == RoomState.AVAILABLE


def test_cancelling_frees_the_room(service):
    booking = book(service, "STUR01", 10, 11)

    cancelled = service.cancel_booking(booking.id)

    assert cancelled.status == BookingLifecycle.CANCELLED
    assert state_of(service, "STUR01", 10, 11) == RoomState.AVAILABLE
    book(service, "STUR01", 10, 11, who="max")  # bookable again


def test_cancelling_twice_is_rejected(service):
    booking = book(service, "STUR01", 10, 11)
    service.cancel_booking(booking.id)

    with pytest.raises(BookingNotActiveError):
        service.cancel_booking(booking.id)


def test_unknown_booking_raises(service):
    with pytest.raises(BookingNotFoundError):
        service.get_booking(999)


def test_ghosted_room_shows_ghosted_and_can_be_booked(service):
    # The 20-minute ghost rule isn't implemented yet, so we set the status by hand.
    booking = book(service, "STUR01", 10, 11)
    with sqlite3.connect(service.db_path) as conn:
        conn.execute("UPDATE bookings SET status = 'ghosted' WHERE id = ?", (booking.id,))

    assert state_of(service, "STUR01", 10, 11) == RoomState.GHOSTED
    assert book(service, "STUR01", 10, 11, who="max").status == BookingLifecycle.ACTIVE
    assert state_of(service, "STUR01", 10, 11) == RoomState.TAKEN


def test_unknown_room_raises(service):
    with pytest.raises(RoomNotFoundError):
        book(service, "NOPE-999", 10, 11)


def test_booking_in_the_past_is_rejected(service):
    with pytest.raises(InvalidBookingError):
        book(service, "STUR01", 6, 7)  # ends before NOW (09:00)


def test_room_id_is_treated_as_data_not_sql(service):
    with pytest.raises(RoomNotFoundError):
        book(service, "x'; DROP TABLE rooms;--", 10, 11)

    assert len(service.availability(NOW, NOW + timedelta(hours=1))) == 5  # rooms still there


def test_availability_filters_by_state_and_capacity(service):
    book(service, "STUR01", 10, 11)
    start, end = NOW.replace(hour=10), NOW.replace(hour=11)

    taken = service.availability(start, end, state=RoomState.TAKEN)
    big = service.availability(start, end, min_capacity=40)

    assert [r.room_id for r in taken] == ["STUR01"]
    assert [r.room_id for r in big] == ["LECH31"]


def test_list_bookings_filters_by_user(service):
    book(service, "STUR01", 10, 11, who="lena")
    book(service, "SEMR01", 10, 11, who="max")

    assert [b.room_id for b in service.list_bookings(booked_by="max")] == ["SEMR01"]


def test_old_database_is_upgraded_in_place(tmp_path):
    # A database created by the first version of the app, before bookings had a status.
    db_path = tmp_path / "old.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            "CREATE TABLE bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, room_id TEXT NOT NULL,"
            " title TEXT NOT NULL, start_utc TEXT NOT NULL, end_utc TEXT NOT NULL,"
            " is_demo INTEGER NOT NULL DEFAULT 0);"
            "INSERT INTO bookings (room_id, title, start_utc, end_utc)"
            " VALUES ('STUR01', 'Old booking', '2026-11-27T10:00:00+00:00',"
            " '2026-11-27T11:00:00+00:00');"
        )

    RoomRepository(db_path).init_schema()

    with sqlite3.connect(db_path) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(bookings)")}
        status = conn.execute("SELECT status FROM bookings").fetchone()[0]
    assert {"booked_by", "status", "created_utc"} <= columns
    assert status == "active"  # existing bookings keep blocking their room
