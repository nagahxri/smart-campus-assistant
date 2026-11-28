"""Live updates for the room board: change notifier, view version, long-poll, status text."""

import threading
import time
from datetime import UTC, datetime, timedelta

import pytest

from app.hardware.simulated import SimulatedSensorAdapter
from app.models.schemas import BookingCreate, LiveOccupancy, Occupancy, RoomState
from app.services.board import BoardService, status_text
from app.services.bookings import BookingService
from app.services.changes import ChangeNotifier
from app.services.repository import RoomRepository
from app.services.rooms import RoomService


@pytest.fixture
def notifier() -> ChangeNotifier:
    return ChangeNotifier()


@pytest.fixture
def sensors() -> SimulatedSensorAdapter:
    return SimulatedSensorAdapter(presence={"STUR01": 0.0})


@pytest.fixture
def bookings(tmp_path, notifier) -> BookingService:
    repository = RoomRepository(tmp_path / "test.db")
    repository.init_schema()
    repository.seed_demo_data(refresh_bookings=False)
    return BookingService(repository.db_path, on_change=notifier.notify)


@pytest.fixture
def board(bookings, sensors, notifier) -> BoardService:
    rooms = RoomService(RoomRepository(bookings.db_path), sensors, presence_threshold=0.5)
    return BoardService(bookings, 60, "Europe/Vienna", rooms=rooms, notifier=notifier)


def book_now(bookings: BookingService, room_id: str = "STUR01") -> int:
    start = datetime.now(UTC) - timedelta(seconds=5)
    request = BookingCreate(
        room_id=room_id, booked_by="lena", start=start, end=start + timedelta(hours=1)
    )
    return bookings.create_booking(request).id


# --- notifier -------------------------------------------------------------------


def test_notifier_wait_times_out_without_changes(notifier):
    assert notifier.wait(notifier.sequence, timeout=0.05) is False


def test_notifier_wakes_waiter_on_change(notifier):
    seen = notifier.sequence
    threading.Timer(0.05, notifier.notify).start()

    assert notifier.wait(seen, timeout=2) is True


def test_booking_writes_notify(bookings, notifier):
    before = notifier.sequence

    booking_id = book_now(bookings)
    bookings.check_in(booking_id)

    assert notifier.sequence == before + 2


# --- version + room status ------------------------------------------------------


def test_version_is_stable_without_changes(board):
    assert board.view("STUR01").version == board.view("STUR01").version


def test_version_changes_when_booking_is_made(board, bookings):
    before = board.view("STUR01").version

    book_now(bookings)

    assert board.view("STUR01").version != before


def test_view_includes_backend_room_status(board, bookings):
    book_now(bookings)

    view = board.view("STUR01")

    assert view.occupancy is Occupancy.GHOST_BOOKING
    assert view.live_occupancy is LiveOccupancy.FREE
    assert view.status_text == "Booked, nobody here yet"


def test_view_says_no_sensor_data_for_room_without_reading(board):
    view = board.view("STUR02")  # the simulator has no signal for STUR02

    assert view.occupancy is Occupancy.UNKNOWN
    assert view.status_text == "No sensor data"


def test_status_text_after_ghost_release(board, bookings):
    booking_id = book_now(bookings)
    bookings.mark_ghosted(booking_id)

    view = board.view("STUR01")

    assert view.booking_state is RoomState.GHOSTED
    assert status_text(view) == "Released: nobody came"


def test_status_text_free_room(board):
    assert board.view("STUR01").status_text == "Free"


# --- long-poll ------------------------------------------------------------------


def test_wait_returns_immediately_without_known_version(board):
    started = time.monotonic()

    board.wait_for_change("STUR01", None, wait_seconds=5)

    assert time.monotonic() - started < 1


def test_wait_returns_immediately_when_version_is_outdated(board):
    started = time.monotonic()

    view = board.wait_for_change("STUR01", "outdated", wait_seconds=5)

    assert view.version != "outdated"
    assert time.monotonic() - started < 1


def test_wait_returns_unchanged_view_after_timeout(board):
    current = board.view("STUR01").version
    started = time.monotonic()

    view = board.wait_for_change("STUR01", current, wait_seconds=0.3)

    assert view.version == current
    assert 0.25 <= time.monotonic() - started < 2


def test_wait_wakes_up_as_soon_as_a_booking_is_made(board, bookings):
    current = board.view("STUR01").version
    threading.Timer(0.2, book_now, args=(bookings,)).start()
    started = time.monotonic()

    view = board.wait_for_change("STUR01", current, wait_seconds=10)

    assert view.version != current
    assert view.current_booking is not None
    assert time.monotonic() - started < 2  # woken by the notifier, not the 10 s timeout


def test_wait_wakes_up_when_presence_changes(board, sensors, notifier):
    current = board.view("STUR01").version

    def someone_walks_in() -> None:
        sensors.set_presence("STUR01", 1.0)
        notifier.notify()

    threading.Timer(0.2, someone_walks_in).start()

    view = board.wait_for_change("STUR01", current, wait_seconds=10)

    assert view.live_occupancy is LiveOccupancy.OCCUPIED
    assert view.status_text == "Occupied, not booked"


def test_wait_ignores_changes_in_other_rooms(board, bookings):
    current = board.view("STUR01").version
    threading.Timer(0.1, book_now, args=(bookings, "SEMR01")).start()

    view = board.wait_for_change("STUR01", current, wait_seconds=0.5)

    assert view.version == current
