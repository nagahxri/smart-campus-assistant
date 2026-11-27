from app.ai.rule_based import RuleBasedAssistant
from app.models.schemas import DataSource, Occupancy, Room, RoomStatus


def status(room_id: str, occupancy: Occupancy, capacity: int = 10) -> RoomStatus:
    return RoomStatus(
        room=Room(id=room_id, name=f"Room {room_id}", building="Main", floor=1, capacity=capacity),
        occupancy=occupancy,
        data_source=DataSource.SIMULATED,
        reason="test",
    )


def test_recommends_smallest_free_room():
    rooms = [
        status("A", Occupancy.FREE, 30),
        status("B", Occupancy.FREE, 8),
        status("C", Occupancy.OCCUPIED),
    ]

    result = RuleBasedAssistant().answer("Where can I study?", rooms)

    assert "Room B" in result.answer
    assert result.recommendations[0].room_id == "B"
    assert result.data_sources == [DataSource.SIMULATED]


def test_reports_ghost_bookings():
    rooms = [status("A", Occupancy.GHOST_BOOKING), status("B", Occupancy.FREE)]

    result = RuleBasedAssistant().answer("Any ghost bookings?", rooms)

    assert [r.room_id for r in result.recommendations] == ["A"]


def test_mentions_rooms_without_data():
    rooms = [status("A", Occupancy.UNKNOWN)]

    result = RuleBasedAssistant().answer("Where can I study?", rooms)

    assert "No sensor data" in result.answer
    assert result.recommendations == []
