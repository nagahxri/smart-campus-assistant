"""Room statuses shaped like app/services/room_catalog.py, for AI tests."""

from collections.abc import Iterable

from app.models.schemas import (
    Booking,
    BookingStatus,
    DataSource,
    InventoryItem,
    Occupancy,
    Room,
    RoomStatus,
    RoomUse,
)

ROOM_USE = {
    Occupancy.FREE: RoomUse.FREE,
    Occupancy.OCCUPIED: RoomUse.IN_USE,
    Occupancy.GHOST_BOOKING: RoomUse.RESERVED_NOT_IN_USE,
    Occupancy.UNKNOWN: RoomUse.UNAVAILABLE,
}


def make_status(
    room_id: str,
    name: str,
    occupancy: Occupancy,
    capacity: int = 10,
    room_type: str | None = None,
    inventory: Iterable[tuple[str, str]] = (),
    booked: bool | None = None,
    occupancy_count: int | None = None,
    booking: Booking | None = None,
    reason: str = "test",
) -> RoomStatus:
    if booked is None:
        booked = booking is not None or occupancy is Occupancy.GHOST_BOOKING
    return RoomStatus(
        room=Room(
            id=room_id,
            name=name,
            building="Main",
            floor=1,
            capacity=capacity,
            room_type=room_type,
            inventory=[InventoryItem(name=n, quantity=q) for n, q in inventory],
        ),
        occupancy=occupancy,
        current_booking=booking,
        data_source=None if occupancy is Occupancy.UNKNOWN else DataSource.SIMULATED,
        reason=reason,
        occupancy_count=occupancy_count,
        booking_status=BookingStatus.BOOKED if booked else BookingStatus.NOT_BOOKED,
        room_status=ROOM_USE[occupancy],
    )


def catalog_rooms(unknown: bool = False) -> list[RoomStatus]:
    """The five sample rooms in their simulated state (or all without sensor data)."""

    def occ(value: Occupancy) -> Occupancy:
        return Occupancy.UNKNOWN if unknown else value

    return [
        make_status(
            "LECH31",
            "Lecture Hall 31",
            occ(Occupancy.OCCUPIED),
            50,
            "Lecture hall",
            [
                ("Projector & screen", "1"),
                ("Microphone & sound system", "1 set"),
                ("PC", "1"),
                ("Whiteboard", "2"),
                ("Power sockets", "20"),
            ],
            booked=True,
            occupancy_count=32,
        ),
        make_status(
            "SEMR01",
            "Seminar Room 1",
            occ(Occupancy.OCCUPIED),
            12,
            "Seminar room",
            [
                ("Projector & screen", "1"),
                ("Whiteboards", "2"),
                ("HDMI / USB-C connections", "2"),
                ("Power sockets", "6"),
            ],
            booked=True,
            occupancy_count=8,
        ),
        make_status(
            "STUR01",
            "Study Room 1",
            occ(Occupancy.FREE),
            14,
            "Study room",
            [("Desks", "6"), ("Power sockets", "8"), ("Whiteboard", "1")],
            booked=False,
            occupancy_count=0,
        ),
        make_status(
            "STUR02",
            "Study Room 2",
            occ(Occupancy.GHOST_BOOKING),
            8,
            "Study room",
            [("Desks", "4"), ("Power sockets", "6"), ("Projector", "1")],
            booked=True,
            occupancy_count=0,
        ),
        make_status(
            "CLAB01",
            "Computer Lab 1",
            occ(Occupancy.OCCUPIED),
            20,
            "Computer lab",
            [
                ("Desktop computers", "20"),
                ("Monitors", "20"),
                ("Projector & screen", "1"),
                ("Whiteboard", "1"),
                ("Power sockets", "24"),
                ("Network / Ethernet ports", "20"),
            ],
            booked=True,
            occupancy_count=15,
        ),
    ]
