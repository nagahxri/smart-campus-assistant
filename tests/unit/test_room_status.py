from datetime import UTC, datetime, timedelta

from app.models.schemas import Booking, DataSource, Occupancy, SensorReading, SensorType
from app.services.rooms import classify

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
