"""What the room board (simulated XIAO ESP32-S3 Sense in Velxio) shows and polls.

The board runs the room's state machine itself (docs/velxio-board.md). This
service only gives it the booking facts it needs, in a small flat shape, and
never decides anything about presence or ghost bookings.
"""

from __future__ import annotations

import hashlib
import time
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.models.schemas import (
    BoardBooking,
    BoardView,
    BookingOut,
    BookingStatus,
    LiveOccupancy,
    Occupancy,
    RoomState,
    RoomStatus,
)
from app.services.bookings import BookingService
from app.services.changes import ChangeNotifier
from app.services.rooms import RoomService

# Window used to ask "what is the room's booking state at this moment?".
_NOW_WINDOW = timedelta(seconds=1)

# Longest a long-poll request is held. Well below Cloudflare's ~100 s proxy timeout
# and the board's HTTP timeout (LONGPOLL_WAIT_S + margin in config.h).
MAX_BOARD_WAIT_SECONDS = 25
# While a request waits, re-check this often: some changes have no event (a booking
# starts or ends, a presence reading goes stale), they just happen with time.
RECHECK_SECONDS = 1.0

# Fields that change every second on their own; they are not part of `version`.
_CLOCK_FIELDS = {"server_time", "seconds_since_start", "seconds_until_ghost_release", "version"}


def status_text(view: BoardView) -> str:
    """Short room status for the board's monitor (max ~26 characters)."""
    if view.current_booking is None and view.booking_state is RoomState.GHOSTED:
        return "Released: nobody came"
    if view.occupancy is None or view.occupancy is Occupancy.UNKNOWN:
        return "No sensor data"
    occupied = view.live_occupancy is LiveOccupancy.OCCUPIED
    if view.current_booking is not None:
        if occupied:
            return "In use (checked in)" if view.checked_in else "In use"
        if view.possible_no_show:
            return "Booked, appears unused"
        return "Booked, nobody here yet"
    if occupied:
        if view.booking_status is BookingStatus.ENDED:
            return "Booking ended, still used"
        return "Occupied, not booked"
    return "Free"


def _version(view: BoardView) -> str:
    stable = view.model_dump_json(exclude=_CLOCK_FIELDS)
    return hashlib.sha1(stable.encode("utf-8"), usedforsecurity=False).hexdigest()[:12]


def _board_booking(booking: BookingOut | None, tz: ZoneInfo) -> BoardBooking | None:
    if booking is None:
        return None
    return BoardBooking(
        id=booking.id,
        title=booking.title,
        booked_by=booking.booked_by,
        start=booking.start,
        end=booking.end,
        start_local=booking.start.astimezone(tz).strftime("%H:%M"),
        end_local=booking.end.astimezone(tz).strftime("%H:%M"),
    )


class BoardService:
    def __init__(
        self,
        bookings: BookingService,
        ghost_grace_seconds: int,
        timezone: str,
        rooms: RoomService | None = None,
        notifier: ChangeNotifier | None = None,
    ) -> None:
        self.bookings = bookings
        self.ghost_grace_seconds = ghost_grace_seconds
        self.tz = ZoneInfo(timezone)
        self.rooms = rooms
        self.notifier = notifier or ChangeNotifier()

    def view(self, room_id: str, now: datetime | None = None) -> BoardView:
        """Raises RoomNotFoundError for an unknown room."""
        now = now or datetime.now(UTC)
        room_name = self.bookings.room_name(room_id)
        current = self.bookings.current_booking(room_id, now)
        upcoming = self.bookings.next_booking(room_id, now)
        state = self._booking_state(room_id, now)

        checked_in = current is not None and current.checked_in_at is not None
        since_start = int((now - current.start).total_seconds()) if current else None
        until_release = None
        if current is not None and not checked_in and since_start is not None:
            until_release = max(0, self.ghost_grace_seconds - since_start)

        view = BoardView(
            room_id=room_id,
            room_name=room_name,
            booking_state=state,
            current_booking=_board_booking(current, self.tz),
            next_booking=_board_booking(upcoming, self.tz),
            checked_in=checked_in,
            seconds_since_start=since_start,
            seconds_until_ghost_release=until_release,
            ghost_grace_seconds=self.ghost_grace_seconds,
            server_time=now.astimezone(UTC),
            **self._room_status_fields(room_id),
        )
        view.status_text = status_text(view)
        view.version = _version(view)
        return view

    def wait_for_change(
        self, room_id: str, known_version: str | None, wait_seconds: float
    ) -> BoardView:
        """Long-poll: return as soon as the room's view differs from `known_version`,
        or after `wait_seconds` with the unchanged view. Raises RoomNotFoundError."""
        deadline = time.monotonic() + max(0.0, min(wait_seconds, MAX_BOARD_WAIT_SECONDS))
        while True:
            seen = self.notifier.sequence  # read before checking, so no change is missed
            view = self.view(room_id)
            remaining = deadline - time.monotonic()
            if known_version is None or view.version != known_version or remaining <= 0:
                return view
            self.notifier.wait(seen, min(remaining, RECHECK_SECONDS))

    def _room_status_fields(self, room_id: str) -> dict:
        status: RoomStatus | None = self.rooms.get_status(room_id) if self.rooms else None
        if status is None:
            return {}
        return {
            "occupancy": status.occupancy,
            "live_occupancy": status.live_occupancy,
            "booking_status": status.booking_status,
            "possible_no_show": status.possible_no_show,
            "data_source": status.data_source,
        }

    def _booking_state(self, room_id: str, now: datetime) -> RoomState:
        for row in self.bookings.availability(now, now + _NOW_WINDOW):
            if row.room_id == room_id:
                return row.state
        return RoomState.AVAILABLE
