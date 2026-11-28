"""Sample rooms for the demo UI.

Inventory and people counts are sample data. They are not sensor readings and
they do not prove that a room is booked. Booking state still comes from SQLite.
"""

from datetime import UTC, datetime

from app.models.schemas import InventoryItem

SAMPLE_OBSERVED_AT = datetime(2026, 11, 28, 8, 0, tzinfo=UTC)
OCCUPANCY_SOURCE = "Camera"


class SampleRoom:
    def __init__(
        self,
        *,
        id: str,
        name: str,
        room_type: str,
        capacity: int,
        inventory: list[tuple[str, str]],
        occupancy_count: int,
        presence: float,
        booked: bool,
        booking_title: str | None = None,
        reason: str | None = None,
    ) -> None:
        self.id = id
        self.name = name
        self.room_type = room_type
        self.capacity = capacity
        self.inventory = [InventoryItem(name=item, quantity=qty) for item, qty in inventory]
        self.occupancy_count = occupancy_count
        self.presence = presence
        self.booked = booked
        self.booking_title = booking_title
        self.reason = reason
        self.occupancy_source = OCCUPANCY_SOURCE


SAMPLE_ROOMS: tuple[SampleRoom, ...] = (
    SampleRoom(
        id="LECH31",
        name="Lecture Hall 31",
        room_type="Lecture hall",
        capacity=50,
        inventory=[
            ("Projector & screen", "1"),
            ("Microphone & sound system", "1 set"),
            ("PC", "1"),
            ("Whiteboard", "2"),
            ("Power sockets", "20"),
        ],
        occupancy_count=32,
        presence=1.0,
        booked=True,
        booking_title="Morning lecture",
    ),
    SampleRoom(
        id="SEMR01",
        name="Seminar Room 1",
        room_type="Seminar room",
        capacity=12,
        inventory=[
            ("Projector & screen", "1"),
            ("Whiteboards", "2"),
            ("HDMI / USB-C connections", "2"),
            ("Power sockets", "6"),
        ],
        occupancy_count=8,
        presence=1.0,
        booked=True,
        booking_title="Seminar session",
    ),
    SampleRoom(
        id="STUR01",
        name="Study Room 1",
        room_type="Study room",
        capacity=14,
        inventory=[
            ("Desks", "6"),
            ("Power sockets", "8"),
            ("Whiteboard", "1"),
        ],
        occupancy_count=0,
        presence=0.0,
        booked=False,
    ),
    SampleRoom(
        id="STUR02",
        name="Study Room 2",
        room_type="Study room",
        capacity=8,
        inventory=[
            ("Desks", "4"),
            ("Power sockets", "6"),
            ("Projector", "1"),
        ],
        occupancy_count=0,
        presence=0.0,
        booked=True,
        booking_title="Reserved study group",
        reason="Room is booked, but no occupants have been detected yet.",
    ),
    SampleRoom(
        id="CLAB01",
        name="Computer Lab 1",
        room_type="Computer lab",
        capacity=20,
        inventory=[
            ("Desktop computers", "20"),
            ("Monitors", "20"),
            ("Projector & screen", "1"),
            ("Whiteboard", "1"),
            ("Power sockets", "24"),
            ("Network / Ethernet ports", "20"),
        ],
        occupancy_count=15,
        presence=1.0,
        booked=True,
        booking_title="Computer lab class",
    ),
)

CATALOG: dict[str, SampleRoom] = {room.id: room for room in SAMPLE_ROOMS}

# Previous demo ids, removed when the sample catalog is seeded.
RETIRED_DEMO_ROOM_IDS = (
    "HS-101",
    "SR-102",
    "LAB-103",
    "SR-104",
    "LH31",
    "SEM1",
    "SR1",
    "SR2",
    "CL1",
)
