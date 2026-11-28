from datetime import UTC, datetime, timedelta

from app.models.schemas import (
    Booking,
    BookingStatus,
    DataSource,
    LiveOccupancy,
    Occupancy,
    RoomUse,
    SensorReading,
    SensorType,
)
from app.services.rooms import classify, describe_room, presence_state, room_use_for

NOW = datetime.now(UTC)
BOOKING = Booking(
    room_id="R1",
    title="Tutorial",
    start=NOW - timedelta(minutes=10),
    end=NOW + timedelta(minutes=50),
)


def presence(value: float) -> SensorReading:
    return SensorReading(
        room_id="R1",
        sensor_type=SensorType.PRESENCE,
        value=value,
        source=DataSource.SIMULATED,
        timestamp=NOW,
    )


def test_booked_and_empty_is_ghost_booking():
    assert classify(BOOKING, presence(0.0), 0.5)[0] is Occupancy.GHOST_BOOKING


def test_not_booked_and_empty_is_free():
    assert classify(None, presence(0.0), 0.5)[0] is Occupancy.FREE


def test_presence_means_occupied_regardless_of_booking():
    assert classify(BOOKING, presence(0.9), 0.5)[0] is Occupancy.OCCUPIED
    assert classify(None, presence(0.9), 0.5)[0] is Occupancy.OCCUPIED


def test_no_sensor_data_is_unknown_never_free():
    assert classify(None, None, 0.5)[0] is Occupancy.UNKNOWN


def test_room_use_labels_match_occupancy():
    assert room_use_for(Occupancy.OCCUPIED) is RoomUse.IN_USE
    assert room_use_for(Occupancy.GHOST_BOOKING) is RoomUse.RESERVED_NOT_IN_USE
    assert room_use_for(Occupancy.FREE) is RoomUse.FREE
    assert room_use_for(Occupancy.UNKNOWN) is RoomUse.UNAVAILABLE


def _booking(start: datetime, end: datetime) -> Booking:
    return Booking(room_id="R1", title="Study", start=start, end=end)


def test_booking_a_free_room_stays_free_until_someone_is_detected():
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    booking = _booking(now - timedelta(minutes=5), now + timedelta(hours=1))
    status, reason, no_show = describe_room(
        booking, None, LiveOccupancy.FREE, now, timedelta(minutes=20)
    )
    assert status is BookingStatus.BOOKED
    assert reason == "Booked, but no occupants detected yet."
    assert no_show is False

    status, reason, no_show = describe_room(
        booking, None, LiveOccupancy.OCCUPIED, now, timedelta(minutes=20)
    )
    assert status is BookingStatus.BOOKED
    assert reason == ""
    assert no_show is False


def test_empty_room_after_the_grace_period_is_a_possible_no_show():
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    booking = _booking(now - timedelta(minutes=21), now + timedelta(minutes=30))
    status, reason, no_show = describe_room(
        booking, None, LiveOccupancy.FREE, now, timedelta(minutes=20)
    )
    assert status is BookingStatus.BOOKED
    assert no_show is True
    assert reason == "This room is booked but appears unused."


def test_no_sensor_data_is_uncertain_and_does_not_flag_a_no_show():
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    booking = _booking(now - timedelta(hours=1), now + timedelta(minutes=10))
    status, reason, no_show = describe_room(
        booking, None, LiveOccupancy.UNCERTAIN, now, timedelta(minutes=20)
    )
    assert status is BookingStatus.BOOKED
    assert reason == "Occupancy could not be confirmed."
    assert no_show is False
    assert presence_state(None, 0.5) is LiveOccupancy.UNCERTAIN


def test_booking_end_keeps_occupancy_separate():
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    ended = _booking(now - timedelta(hours=2), now - timedelta(minutes=5))
    status, reason, _no_show = describe_room(
        None, ended, LiveOccupancy.FREE, now, timedelta(minutes=20)
    )
    assert status is BookingStatus.NOT_BOOKED
    assert reason == ""

    status, reason, _no_show = describe_room(
        None, ended, LiveOccupancy.OCCUPIED, now, timedelta(minutes=20)
    )
    assert status is BookingStatus.ENDED
    assert reason == "Booking has ended, but the room is still occupied."


def test_unbooked_occupied_room_is_not_available():
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    status, reason, no_show = describe_room(
        None, None, LiveOccupancy.OCCUPIED, now, timedelta(minutes=20)
    )
    assert status is BookingStatus.NOT_BOOKED
    assert reason == "Occupied without an active booking."
    assert no_show is False


def test_presence_reading_does_not_use_the_booking():
    assert presence_state(presence(0.9), 0.5) is LiveOccupancy.OCCUPIED
    assert presence_state(presence(0.0), 0.5) is LiveOccupancy.FREE
