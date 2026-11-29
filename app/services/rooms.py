"""Combines bookings (database) with presence (sensors) into a room status.

This is the core business logic: it is pure, deterministic and easy to test.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from app.hardware.base import HardwareUnavailableError, SensorAdapter
from app.models.schemas import (
    Booking,
    BookingStatus,
    LiveOccupancy,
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


def presence_state(presence: SensorReading | None, threshold: float) -> LiveOccupancy:
    """Occupancy from the presence reading alone. Missing data is uncertain, never free.

    A reading below the threshold is the presence sensor reporting nobody. This project
    has no sound sensor, so silence is not used as evidence.
    """
    if presence is None:
        return LiveOccupancy.UNCERTAIN
    if presence.value >= threshold:
        return LiveOccupancy.OCCUPIED
    return LiveOccupancy.FREE


def describe_room(
    booking: Booking | None,
    ended: Booking | None,
    live: LiveOccupancy,
    now: datetime,
    grace: timedelta,
) -> tuple[BookingStatus, str, bool]:
    """Booking label, explanation, and whether a no-show should be flagged.

    The booking row is not changed. A no-show stays booked.
    """
    if live is LiveOccupancy.UNCERTAIN:
        status = BookingStatus.BOOKED if booking else BookingStatus.NOT_BOOKED
        return status, "Occupancy could not be confirmed.", False
    if booking is not None and live is LiveOccupancy.FREE:
        if now > booking.start + grace:
            return (
                BookingStatus.BOOKED,
                "This room is booked but appears unused.",
                True,
            )
        return BookingStatus.BOOKED, "Booked, but no occupants detected yet.", False
    if booking is not None:
        return BookingStatus.BOOKED, "", False
    if live is LiveOccupancy.OCCUPIED and ended is not None:
        return (
            BookingStatus.ENDED,
            "Booking has ended, but the room is still occupied.",
            False,
        )
    if live is LiveOccupancy.OCCUPIED:
        return BookingStatus.NOT_BOOKED, "Occupied without an active booking.", False
    return BookingStatus.NOT_BOOKED, "", False


def shown_occupancy_count(live: LiveOccupancy, sample_count: int | None) -> int | None:
    """Show a sample headcount only when it agrees with the presence reading."""
    if sample_count is None or live is LiveOccupancy.UNCERTAIN:
        return None
    if live is LiveOccupancy.OCCUPIED and sample_count > 0:
        return sample_count
    if live is LiveOccupancy.FREE and sample_count == 0:
        return sample_count
    return None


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
        self,
        repository: RoomRepository,
        sensors: SensorAdapter,
        presence_threshold: float,
        no_show_grace: timedelta = timedelta(minutes=20),
    ) -> None:
        self.repository = repository
        self.sensors = sensors
        self.presence_threshold = presence_threshold
        self.no_show_grace = no_show_grace

    def _status(self, room: Room) -> RoomStatus:
        booking = self.repository.current_booking(room.id)
        try:
            presence = self.sensors.read(room.id, SensorType.PRESENCE)
        except HardwareUnavailableError as exc:
            logger.info("No presence data for %s: %s", room.id, exc)
            presence = None
        occupancy, _classified_reason = classify(booking, presence, self.presence_threshold)
        room, _sample_reason, sample_count, occupancy_source = _with_catalog(room)
        live = presence_state(presence, self.presence_threshold)
        now = datetime.now(UTC)
        ended = None if booking is not None else self.repository.latest_ended_booking(room.id, now)
        booking_status, reason, no_show = describe_room(
            booking, ended, live, now, self.no_show_grace
        )
        belongings = self.repository.open_belongings(room.id)
        return RoomStatus(
            room=room,
            occupancy=occupancy,
            current_booking=booking,
            presence=presence,
            data_source=presence.source if presence else None,
            reason=reason,
            occupancy_count=shown_occupancy_count(live, sample_count),
            booking_status=booking_status,
            live_occupancy=live,
            possible_no_show=no_show,
            ended_booking=ended if booking_status is BookingStatus.ENDED else None,
            room_status=room_use_for(occupancy),
            occupancy_source=occupancy_source,
            measured_at=SAMPLE_OBSERVED_AT if sample_count is not None else None,
            belongings_left=belongings is not None,
            belongings_booking=belongings[0] if belongings else None,
            belongings_detected_at=belongings[1] if belongings else None,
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
