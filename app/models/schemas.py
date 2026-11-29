"""Shared data models. These ARE the API contract - see docs/api-contracts.md.

Changing a field here affects every team member. Announce it first.
"""

import typing
import uuid
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, BaseModel, Field, model_validator


class DataSource(StrEnum):
    """Where a sensor reading came from. Shown in the UI so we never pass
    simulated data off as real hardware data."""

    SIMULATED = "simulated"
    HARDWARE = "hardware"


class SensorType(StrEnum):
    # Generic, board-independent types. Add new ones only once the real
    # PSoC Edge E84 / Live Lab signal is confirmed (docs/hardware-integration.md).
    PRESENCE = "presence"  # 0.0 = nobody detected, 1.0 = definitely someone there


class SensorReading(BaseModel):
    room_id: str
    sensor_type: SensorType
    value: float
    unit: str | None = None
    source: DataSource
    device_id: str | None = None
    timestamp: datetime  # timezone-aware, UTC


class SensorReadingIn(BaseModel):
    """Payload a hardware bridge pushes to POST /api/v1/sensors/readings."""

    room_id: str = Field(min_length=1, max_length=64)
    sensor_type: SensorType
    value: float
    unit: str | None = Field(default=None, max_length=16)
    device_id: str | None = Field(default=None, max_length=64)
    timestamp: datetime | None = None  # server time is used if omitted


class InventoryItem(BaseModel):
    """Equipment stored with a room. Separate from live status and bookings."""

    name: str = Field(max_length=80)
    quantity: str = Field(max_length=16)


class Room(BaseModel):
    id: str
    name: str
    building: str
    floor: int
    capacity: int
    room_type: str | None = None
    inventory: list[InventoryItem] = Field(default_factory=list)


class Booking(BaseModel):
    room_id: str
    title: str
    start: datetime
    end: datetime


class Occupancy(StrEnum):
    FREE = "free"  # not booked, nobody detected
    OCCUPIED = "occupied"  # someone detected
    GHOST_BOOKING = "ghost_booking"  # booked, but nobody detected
    UNKNOWN = "unknown"  # no usable sensor data - never guess "free"


class BookingStatus(StrEnum):
    """Whether the calendar has a reservation. Independent of who is in the room."""

    BOOKED = "booked"
    NOT_BOOKED = "not_booked"
    ENDED = "ended"  # the reservation is over and people are still inside


class LiveOccupancy(StrEnum):
    """Who is physically in the room, from the presence reading only. A booking never sets this."""

    OCCUPIED = "occupied"
    FREE = "free"
    UNCERTAIN = "uncertain"


class RoomUse(StrEnum):
    """What the room looks like right now. A booking does not by itself mean in use."""

    IN_USE = "in_use"
    RESERVED_NOT_IN_USE = "reserved_not_in_use"
    FREE = "free"
    UNAVAILABLE = "unavailable"


class RoomStatus(BaseModel):
    room: Room
    occupancy: Occupancy
    current_booking: Booking | None = None
    presence: SensorReading | None = None
    data_source: DataSource | None = None
    reason: str
    occupancy_count: int | None = None  # sample people count, not a sensor reading
    booking_status: BookingStatus | None = None
    live_occupancy: LiveOccupancy | None = None
    possible_no_show: bool = False
    ended_booking: Booking | None = None
    room_status: RoomUse | None = None
    occupancy_source: str | None = None  # sample label, e.g. Camera; never a booking source
    measured_at: datetime | None = None


class StaffNotificationStatus(StrEnum):
    """Whether campus staff were told about a possible unattended item."""

    SENT = "sent"
    NOT_SENT = "not_sent"
    FAILED = "failed"


class ItemCollectionStatus(StrEnum):
    """Whether the item was physically taken to Lost & Found. Independent of notification."""

    NOT_COLLECTED = "not_collected"
    COLLECTED = "collected"


class LostItemReport(BaseModel):
    """A possible unattended item. The report never names what the object is."""

    id: str
    room_id: str
    room_name: str
    detected_at: datetime
    description: str = Field(max_length=240)
    staff_notification_status: StaffNotificationStatus
    item_collection_status: ItemCollectionStatus
    collected_at: datetime | None = None
    collection_location: str | None = Field(default=None, max_length=120)
    related_booking_end: datetime | None = None


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class Recommendation(BaseModel):
    room_id: str
    room_name: str
    occupancy: Occupancy
    note: str


class AskResponse(BaseModel):
    answer: str
    recommendations: list[Recommendation] = []
    assistant: str  # which assistant implementation answered
    data_sources: list[DataSource] = []


# --- Booking -----------------------------------------------------------------
# See docs/booking.md for the rules and app/services/bookings.py for the SQL.

# Longest single booking session. The booking dialog reads this value too (pages.py).
MAX_BOOKING_HOURS = 5
MAX_BOOKING_DURATION = timedelta(hours=MAX_BOOKING_HOURS)
MAX_BOOKING_MESSAGE = f"{MAX_BOOKING_HOURS} hours is the maximum for one booking session."


class BookingLifecycle(StrEnum):
    """Lifecycle of one booking row (stored in bookings.status)."""

    ACTIVE = "active"  # the room is reserved for this slot
    CANCELLED = "cancelled"  # the user gave the slot back
    # Nobody showed up. The room page can flag this; nothing sets it automatically.
    GHOSTED = "ghosted"


class RoomState(StrEnum):
    """A room's booking state for a time window, derived from its bookings."""

    AVAILABLE = "available"  # no booking overlaps -> can be booked
    TAKEN = "taken"  # an active booking overlaps -> cannot be booked
    GHOSTED = "ghosted"  # only a ghosted booking overlaps -> released, can be booked


class BookingCreate(BaseModel):
    """Body of POST /api/v1/bookings. Times must include a timezone offset."""

    room_id: str = Field(min_length=1, max_length=64)
    booked_by: str = Field(min_length=1, max_length=100)
    title: str = Field(default="Room booking", min_length=1, max_length=200)
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def check_times(self) -> Self:
        if self.end <= self.start:
            raise ValueError("end must be after start")
        if self.end - self.start > MAX_BOOKING_DURATION:
            raise ValueError(MAX_BOOKING_MESSAGE)
        return self


class BookingGhostIn(BaseModel):
    event_id: uuid.UUID
    room_id: str = Field(min_length=1, max_length=64)
    device_id: str = Field(min_length=1, max_length=128)
    empty_seconds: int = Field(strict=True, gt=0, le=2**63 - 1)
    source: typing.Literal["simulated", "hardware"]


class BookingGhostOut(BookingGhostIn):
    booking_id: int
    received_at: datetime


class BookingOut(BaseModel):
    id: int
    room_id: str
    title: str
    booked_by: str | None = None  # demo bookings have no user
    start: datetime
    end: datetime
    status: BookingLifecycle
    created: datetime | None = None
    no_show_event: BookingGhostOut | None = None


class RoomAvailability(BaseModel):
    room_id: str
    room_name: str
    capacity: int
    state: RoomState
    start: datetime  # the window that was checked
    end: datetime
