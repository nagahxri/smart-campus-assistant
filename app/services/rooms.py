"""Combines bookings (database) with presence (sensors) into a room status.

This is the core business logic: it is pure, deterministic and easy to test.
"""

from __future__ import annotations

import logging

from app.hardware.base import HardwareUnavailableError, SensorAdapter
from app.models.schemas import (
    Booking,
    BookingStatus,
    Occupancy,
    Room,
    RoomStatus,
    RoomUse,
    SensorReading,
    SensorType,
)
from app.services.repository import RoomRepository
from app.services.room_catalog import CATALOG, SAMPLE_OBSERVED_AT, SAMPLE_ROOMS

logger = logging.getLogger(__name__)


def classify(
    booking: Booking | None, presence: SensorReading | None, threshold: float
) -> tuple[Occupancy, str]:
    """Decide a room's occupancy. Without sensor data we say UNKNOWN - we
    never tell a student a room is free when we cannot see it."""
    if presence is None:
        return Occupancy.UNKNOWN, "No sensor data available for this room right now."
    someone_there = presence.value >= threshold
    if someone_there:
        return Occupancy.OCCUPIED, "Presence detected in the room."
    if booking is not None:
        return Occupancy.GHOST_BOOKING, f"Booked for '{booking.title}', but nobody is detected."
    return Occupancy.FREE, "Not booked and nobody detected."


def room_use_for(occupancy: Occupancy) -> RoomUse:
    """Map the combined occupancy enum onto the label shown on room cards."""
    return {
        Occupancy.OCCUPIED: RoomUse.IN_USE,
        Occupancy.GHOST_BOOKING: RoomUse.RESERVED_NOT_IN_USE,
        Occupancy.FREE: RoomUse.FREE,
        Occupancy.UNKNOWN: RoomUse.UNAVAILABLE,
    }[occupancy]


def _with_catalog(room: Room) -> tuple[Room, str | None, int | None, str | None]:
    profile = CATALOG.get(room.id)
    if profile is None:
        return room, None, None, None
    enriched = room.model_copy(
        update={"room_type": profile.room_type, "inventory": list(profile.inventory)}
    )
    return enriched, profile.reason, profile.occupancy_count, profile.occupancy_source


class RoomService:
    def __init__(
        self, repository: RoomRepository, sensors: SensorAdapter, presence_threshold: float
    ) -> None:
        self.repository = repository
        self.sensors = sensors
        self.presence_threshold = presence_threshold

    def _status(self, room: Room) -> RoomStatus:
        booking = self.repository.current_booking(room.id)
        try:
            presence = self.sensors.read(room.id, SensorType.PRESENCE)
        except HardwareUnavailableError as exc:
            logger.info("No presence data for %s: %s", room.id, exc)
            presence = None
        occupancy, classified_reason = classify(booking, presence, self.presence_threshold)
        room, sample_reason, occupancy_count, occupancy_source = _with_catalog(room)
        if sample_reason is not None:
            reason = sample_reason
        elif occupancy_count is not None:
            reason = ""
        else:
            reason = classified_reason
        return RoomStatus(
            room=room,
            occupancy=occupancy,
            current_booking=booking,
            presence=presence,
            data_source=presence.source if presence else None,
            reason=reason,
            occupancy_count=occupancy_count,
            booking_status=BookingStatus.BOOKED if booking else BookingStatus.NOT_BOOKED,
            room_status=room_use_for(occupancy),
            occupancy_source=occupancy_source,
            measured_at=SAMPLE_OBSERVED_AT if occupancy_count is not None else None,
            ghost_released_at=self.repository.ghost_released_at(room.id),
        )

    def list_statuses(self) -> list[RoomStatus]:
        order = {sample.id: index for index, sample in enumerate(SAMPLE_ROOMS)}
        rooms = sorted(
            self.repository.list_rooms(),
            key=lambda room: (order.get(room.id, len(order)), room.id),
        )
        return [self._status(room) for room in rooms]

    def get_status(self, room_id: str) -> RoomStatus | None:
        room = self.repository.get_room(room_id)
        return self._status(room) if room else None
