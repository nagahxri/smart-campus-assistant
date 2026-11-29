"""Facts the room board polls. The board decides; the backend only records.

The board (firmware/velxio_roma) reads this view every few seconds and applies
its own rules with its own sensors:
  * ghost      - no motion for 20 minutes after the start -> POST /bookings/{id}/ghost
  * belongings - object still on the desk 1 minute after the end
                 -> POST /bookings/{id}/belongings
Durations are computed here from the server clock, so the board needs no clock.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.models.schemas import BoardView
from app.services.bookings import BookingService, RoomNotFoundError


def _seconds(later: datetime, earlier: datetime) -> int:
    return int((later - earlier).total_seconds())


def build_board_view(
    bookings: BookingService, room_id: str, now: datetime | None = None
) -> BoardView:
    now = now or datetime.now(UTC)
    if not bookings.room_exists(room_id):
        raise RoomNotFoundError(room_id)
    current = bookings.current_booking(room_id, now)
    previous = bookings.previous_booking(room_id, now)
    return BoardView(
        room_id=room_id,
        server_time=now,
        current_booking_id=current.id if current else None,
        seconds_since_start=_seconds(now, current.start) if current else None,
        seconds_until_end=_seconds(current.end, now) if current else None,
        previous_booking_id=previous.id if previous else None,
        seconds_since_previous_end=_seconds(now, previous.end) if previous else None,
        previous_belongings_left=bool(
            previous and previous.belongings_detected_at and not previous.belongings_cleared_at
        ),
    )
