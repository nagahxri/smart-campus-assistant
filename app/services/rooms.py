"""Combines bookings (database) with presence (sensors) into a room status.

This is the core business logic: it is pure, deterministic and easy to test.
"""

from __future__ import annotations

import logging

from app.hardware.base import HardwareUnavailableError, SensorAdapter
from app.models.schemas import Booking, Occupancy, RoomStatus, SensorReading, SensorType
from app.services.repository import RoomRepository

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


class RoomService:
    def __init__(
        self, repository: RoomRepository, sensors: SensorAdapter, presence_threshold: float
    ) -> None:
        self.repository = repository
        self.sensors = sensors
        self.presence_threshold = presence_threshold

    def _status(self, room) -> RoomStatus:
        booking = self.repository.current_booking(room.id)
        try:
            presence = self.sensors.read(room.id, SensorType.PRESENCE)
        except HardwareUnavailableError as exc:
            logger.info("No presence data for %s: %s", room.id, exc)
            presence = None
        occupancy, reason = classify(booking, presence, self.presence_threshold)
        return RoomStatus(
            room=room,
            occupancy=occupancy,
            current_booking=booking,
            presence=presence,
            data_source=presence.source if presence else None,
            reason=reason,
        )

    def list_statuses(self) -> list[RoomStatus]:
        return [self._status(room) for room in self.repository.list_rooms()]

    def get_status(self, room_id: str) -> RoomStatus | None:
        room = self.repository.get_room(room_id)
        return self._status(room) if room else None
