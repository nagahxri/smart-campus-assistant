"""Room board support: check-in, board-decided ghost release, board view, migration.
Runs against a real temporary SQLite file with a fixed "now"."""

import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from app.hardware.ingest import IngestSensorAdapter
from app.models.schemas import (
    BookingCreate,
    BookingLifecycle,
    DataSource,
    RoomState,
    SensorReadingIn,
    SensorType,
)
from app.services.board import BoardService
from app.services.bookings import (
    BookingNotActiveError,
    BookingNotFoundError,
    BookingService,
    RoomNotFoundError,
)
from app.services.repository import RoomRepository

NOW = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)  # 10:00 in Vienna
GRACE = 60


@pytest.fixture
def repository(tmp_path) -> RoomRepository:
    repository = RoomRepository(tmp_path / "test.db")
    repository.init_schema()
    repository.seed_demo_data(refresh_bookings=False)
    return repository


@pytest.fixture
def service(repository) -> BookingService:
    return BookingService(repository.db_path)


@pytest.fixture
def board(service) -> BoardService:
    return BoardService(service, ghost_grace_seconds=GRACE, timezone="Europe/Vienna")


def book(service: BookingService, start: datetime, minutes: int = 60, room_id: str = "STUR01"):
    request = BookingCreate(
        room_id=room_id,
        booked_by="lena",
        title="Exam prep",
        start=start,
        end=start + timedelta(minutes=minutes),
    )
    return service.create_booking(request, now=start - timedelta(minutes=1))


# --- check-in -------------------------------------------------------------------


def test_check_in_sets_time_and_is_idempotent(service):
    booking = book(service, NOW - timedelta(minutes=5))

    first = service.check_in(booking.id, now=NOW)
    again = service.check_in(booking.id, now=NOW + timedelta(minutes=3))

    assert first.checked_in_at == NOW
    assert again.checked_in_at == NOW  # the first check-in time is kept
    assert again.status is BookingLifecycle.ACTIVE


def test_check_in_before_start_is_refused(service):
    booking = book(service, NOW + timedelta(minutes=30))

    with pytest.raises(BookingNotActiveError, match="has not started"):
        service.check_in(booking.id, now=NOW)


def test_check_in_cancelled_booking_is_refused(service):
    booking = book(service, NOW - timedelta(minutes=5))
    service.cancel_booking(booking.id)

    with pytest.raises(BookingNotActiveError, match="cancelled"):
        service.check_in(booking.id, now=NOW)


def test_check_in_unknown_booking_is_not_found(service):
    with pytest.raises(BookingNotFoundError):
        service.check_in(999, now=NOW)


# --- ghost (decided by the board) ----------------------------------------------


def test_ghost_releases_started_unchecked_booking(service):
    booking = book(service, NOW - timedelta(minutes=2))

    ghosted = service.mark_ghosted(booking.id, now=NOW)

    assert ghosted.status is BookingLifecycle.GHOSTED
    assert ghosted.ghosted_at == NOW
    states = {a.room_id: a.state for a in service.availability(NOW, NOW + timedelta(minutes=1))}
    assert states["STUR01"] is RoomState.GHOSTED  # released: can be booked again


def test_ghost_refused_after_check_in(service):
    booking = book(service, NOW - timedelta(minutes=2))
    service.check_in(booking.id, now=NOW - timedelta(minutes=1))

    with pytest.raises(BookingNotActiveError, match="checked in"):
        service.mark_ghosted(booking.id, now=NOW)
    assert service.get_booking(booking.id).status is BookingLifecycle.ACTIVE


def test_ghost_refused_before_start(service):
    booking = book(service, NOW + timedelta(minutes=10))

    with pytest.raises(BookingNotActiveError, match="has not started"):
        service.mark_ghosted(booking.id, now=NOW)


def test_ghost_refused_after_end(service):
    booking = book(service, NOW - timedelta(minutes=90), minutes=60)

    with pytest.raises(BookingNotActiveError, match="has already ended"):
        service.mark_ghosted(booking.id, now=NOW)


def test_ghost_twice_is_refused(service):
    booking = book(service, NOW - timedelta(minutes=2))
    service.mark_ghosted(booking.id, now=NOW)

    with pytest.raises(BookingNotActiveError, match="ghosted"):
        service.mark_ghosted(booking.id, now=NOW)


def test_released_room_can_be_booked_again(service):
    booking = book(service, NOW - timedelta(minutes=2))
    service.mark_ghosted(booking.id, now=NOW)

    request = BookingCreate(
        room_id="STUR01", booked_by="max", start=NOW, end=NOW + timedelta(minutes=30)
    )
    assert service.create_booking(request, now=NOW).status is BookingLifecycle.ACTIVE


def test_repository_reports_ghost_release_for_current_slot(repository, service):
    booking = book(service, NOW - timedelta(minutes=2))
    assert repository.ghost_released_at("STUR01", at=NOW) is None

    service.mark_ghosted(booking.id, now=NOW)

    assert repository.ghost_released_at("STUR01", at=NOW) == NOW
    assert repository.current_booking("STUR01", at=NOW) is None  # no longer blocks the room
    assert repository.ghost_released_at("STUR01", at=NOW + timedelta(hours=2)) is None


# --- board view -----------------------------------------------------------------


def test_board_view_without_bookings(board):
    view = board.view("STUR01", now=NOW)

    assert view.room_name == "Study Room 1"
    assert view.booking_state is RoomState.AVAILABLE
    assert view.current_booking is None
    assert view.next_booking is None
    assert view.checked_in is False
    assert view.seconds_since_start is None
    assert view.seconds_until_ghost_release is None
    assert view.ghost_grace_seconds == GRACE


def test_board_view_running_booking_counts_down(board, service):
    booking = book(service, NOW - timedelta(seconds=20))
    later = book(service, NOW + timedelta(hours=2))

    view = board.view("STUR01", now=NOW)

    assert view.booking_state is RoomState.TAKEN
    assert view.current_booking.id == booking.id
    assert view.current_booking.booked_by == "lena"
    assert view.current_booking.start_local == "09:59"  # Europe/Vienna, UTC+1
    assert view.next_booking.id == later.id
    assert view.seconds_since_start == 20
    assert view.seconds_until_ghost_release == 40


def test_board_view_checked_in_has_no_release_countdown(board, service):
    booking = book(service, NOW - timedelta(seconds=20))
    service.check_in(booking.id, now=NOW)

    view = board.view("STUR01", now=NOW)

    assert view.checked_in is True
    assert view.seconds_until_ghost_release is None


def test_board_view_after_ghost_release(board, service):
    booking = book(service, NOW - timedelta(minutes=2))
    service.mark_ghosted(booking.id, now=NOW)

    view = board.view("STUR01", now=NOW)

    assert view.booking_state is RoomState.GHOSTED
    assert view.current_booking is None


def test_board_view_unknown_room(board):
    with pytest.raises(RoomNotFoundError):
        board.view("NOPE", now=NOW)


# --- ingest label + migration ---------------------------------------------------


def test_ingest_labels_readings_as_simulated_board_when_configured():
    adapter = IngestSensorAdapter(source=DataSource.SIMULATED_BOARD)
    adapter.ingest(SensorReadingIn(room_id="STUR01", sensor_type=SensorType.PRESENCE, value=1.0))

    reading = adapter.read("STUR01", SensorType.PRESENCE)

    assert reading.source is DataSource.SIMULATED_BOARD


def test_ingest_defaults_to_hardware_label():
    assert IngestSensorAdapter().source is DataSource.HARDWARE


def test_ingest_refuses_plain_simulated_label():
    with pytest.raises(ValueError):
        IngestSensorAdapter(source=DataSource.SIMULATED)


def test_old_database_gets_check_in_and_ghost_columns(tmp_path):
    db_path = tmp_path / "old.db"
    with sqlite3.connect(db_path) as conn:
        conn.executescript(
            "CREATE TABLE rooms (id TEXT PRIMARY KEY, name TEXT NOT NULL, "
            "building TEXT NOT NULL, floor INTEGER NOT NULL, capacity INTEGER NOT NULL);"
            "CREATE TABLE bookings (id INTEGER PRIMARY KEY AUTOINCREMENT, room_id TEXT NOT NULL, "
            "title TEXT NOT NULL, start_utc TEXT NOT NULL, end_utc TEXT NOT NULL, "
            "is_demo INTEGER NOT NULL DEFAULT 0);"
        )
    conn.close()

    RoomRepository(db_path).init_schema()

    with sqlite3.connect(db_path) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(bookings)")}
    conn.close()
    assert {"checked_in_utc", "ghosted_utc", "status", "booked_by"} <= columns
