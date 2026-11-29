"""Room board rules on the backend: it records ghost / belongings reports and
serves the board its facts. The board itself makes the decisions."""

from datetime import UTC, datetime, timedelta

import pytest

from app.hardware.ingest import IngestSensorAdapter
from app.models.schemas import BookingCreate, BookingLifecycle, DataSource, SensorReadingIn
from app.services.board import build_board_view
from app.services.bookings import BookingNotActiveError, BookingService, RoomNotFoundError
from app.services.repository import RoomRepository

NOW = datetime(2026, 11, 27, 9, 0, tzinfo=UTC)
ROOM = "STUR02"


@pytest.fixture
def repository(tmp_path) -> RoomRepository:
    repository = RoomRepository(tmp_path / "test.db")
    repository.init_schema()
    repository.seed_demo_data(refresh_bookings=False)
    return repository


@pytest.fixture
def service(repository) -> BookingService:
    return BookingService(repository.db_path)


def book(service: BookingService, start: datetime, end: datetime, title="Exam prep"):
    request = BookingCreate(room_id=ROOM, booked_by="lena", title=title, start=start, end=end)
    return service.create_booking(request, now=start - timedelta(minutes=1))


def test_board_marks_running_booking_as_ghosted(service):
    booking = book(service, NOW - timedelta(minutes=25), NOW + timedelta(minutes=35))

    ghosted = service.mark_ghosted(booking.id, now=NOW)

    assert ghosted.status is BookingLifecycle.GHOSTED
    assert service.current_booking(ROOM, NOW) is None


def test_ghost_is_refused_before_the_booking_starts(service):
    booking = book(service, NOW + timedelta(minutes=10), NOW + timedelta(hours=1))

    with pytest.raises(BookingNotActiveError, match="has not started yet"):
        service.mark_ghosted(booking.id, now=NOW)


def test_ghost_is_refused_after_the_booking_ended(service):
    booking = book(service, NOW - timedelta(hours=2), NOW - timedelta(hours=1))

    with pytest.raises(BookingNotActiveError, match="has already ended"):
        service.mark_ghosted(booking.id, now=NOW)


def test_belongings_report_is_refused_while_booking_runs(service):
    booking = book(service, NOW - timedelta(minutes=10), NOW + timedelta(minutes=50))

    with pytest.raises(BookingNotActiveError, match="has not ended yet"):
        service.report_belongings(booking.id, left=True, now=NOW)


def test_belongings_left_then_cleared(service):
    booking = book(service, NOW - timedelta(hours=1), NOW - timedelta(minutes=2))

    left = service.report_belongings(booking.id, left=True, now=NOW)
    cleared = service.report_belongings(booking.id, left=False, now=NOW + timedelta(minutes=5))

    assert left.belongings_detected_at == NOW
    assert left.belongings_cleared_at is None
    assert cleared.belongings_cleared_at == NOW + timedelta(minutes=5)


def test_repeated_belongings_report_keeps_first_detection_time(service):
    booking = book(service, NOW - timedelta(hours=1), NOW - timedelta(minutes=2))
    service.report_belongings(booking.id, left=True, now=NOW)

    again = service.report_belongings(booking.id, left=True, now=NOW + timedelta(minutes=1))

    assert again.belongings_detected_at == NOW


def test_open_belongings_flag_follows_board_reports(service, repository):
    booking = book(service, NOW - timedelta(hours=1), NOW - timedelta(minutes=2))
    assert repository.open_belongings(ROOM) is None

    service.report_belongings(booking.id, left=True, now=NOW)
    flagged = repository.open_belongings(ROOM)
    service.report_belongings(booking.id, left=False, now=NOW + timedelta(minutes=1))

    assert flagged is not None
    assert flagged[0].title == "Exam prep"
    assert repository.open_belongings(ROOM) is None


def test_board_view_without_bookings_has_no_ids(service):
    view = build_board_view(service, ROOM, now=NOW)

    assert view.current_booking_id is None
    assert view.previous_booking_id is None
    assert view.previous_belongings_left is False


def test_board_view_gives_current_and_previous_booking_timings(service):
    previous = book(service, NOW - timedelta(hours=2), NOW - timedelta(minutes=30), "Earlier")
    current = book(service, NOW - timedelta(minutes=5), NOW + timedelta(minutes=55), "Now")
    service.report_belongings(previous.id, left=True, now=NOW)

    view = build_board_view(service, ROOM, now=NOW)

    assert view.current_booking_id == current.id
    assert view.seconds_since_start == 300
    assert view.seconds_until_end == 3300
    assert view.previous_booking_id == previous.id
    assert view.seconds_since_previous_end == 1800
    assert view.previous_belongings_left is True


def test_ghosted_booking_is_not_the_previous_booking(service):
    earlier = book(service, NOW - timedelta(hours=3), NOW - timedelta(hours=2))
    ghosted = book(service, NOW - timedelta(hours=1), NOW - timedelta(minutes=20))
    service.mark_ghosted(ghosted.id, now=NOW - timedelta(minutes=30))

    view = build_board_view(service, ROOM, now=NOW)

    assert view.previous_booking_id == earlier.id


def test_board_view_for_unknown_room_raises(service):
    with pytest.raises(RoomNotFoundError):
        build_board_view(service, "NOPE", now=NOW)


def test_velxio_readings_are_labelled_simulated_board_never_hardware():
    adapter = IngestSensorAdapter(source=DataSource.SIMULATED_BOARD)

    reading = adapter.ingest(SensorReadingIn(room_id=ROOM, sensor_type="presence", value=1.0))

    assert reading.source is DataSource.SIMULATED_BOARD
