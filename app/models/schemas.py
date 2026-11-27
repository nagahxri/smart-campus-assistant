"""Shared data models. These ARE the API contract - see docs/api-contracts.md.

Changing a field here affects every team member. Announce it first.
"""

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


class Room(BaseModel):
    id: str
    name: str
    building: str
    floor: int
    capacity: int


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


class RoomStatus(BaseModel):
    room: Room
    occupancy: Occupancy
    current_booking: Booking | None = None
    presence: SensorReading | None = None
    data_source: DataSource | None = None
    reason: str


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

MAX_BOOKING_DURATION = timedelta(hours=8)


class BookingStatus(StrEnum):
    """Lifecycle of one booking row (stored in bookings.status)."""

    ACTIVE = "active"  # the room is reserved for this slot
    CANCELLED = "cancelled"  # the user gave the slot back
    # Nobody showed up within 20 minutes of the start. Set by the ghost rule,
    # which is planned but NOT implemented yet (docs/booking.md).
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
            raise ValueError(f"a booking may last at most {MAX_BOOKING_DURATION}")
        return self


class BookingOut(BaseModel):
    id: int
    room_id: str
    title: str
    booked_by: str | None = None  # demo bookings have no user
    start: datetime
    end: datetime
    status: BookingStatus
    created: datetime | None = None


class RoomAvailability(BaseModel):
    room_id: str
    room_name: str
    capacity: int
    state: RoomState
    start: datetime  # the window that was checked
    end: datetime
