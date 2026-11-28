"""Booking endpoints. Each handler only translates HTTP <-> BookingService;
the rules and the SQL live in app/services/bookings.py."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime

from app.api.deps import get_booking_service, require_ingest_token
from app.models.schemas import (
    BookingCreate,
    BookingLifecycle,
    BookingOut,
    RoomAvailability,
    RoomState,
)
from app.services.bookings import (
    BookingError,
    BookingNotActiveError,
    BookingNotFoundError,
    BookingService,
    InvalidBookingError,
    RoomNotFoundError,
    RoomTakenError,
)

router = APIRouter(prefix="/api/v1/bookings", tags=["bookings"])

BookingServiceDep = Annotated[BookingService, Depends(get_booking_service)]

# Which HTTP status each booking error becomes.
STATUS_FOR_ERROR: dict[type[BookingError], int] = {
    RoomNotFoundError: 404,
    BookingNotFoundError: 404,
    RoomTakenError: 409,
    BookingNotActiveError: 409,
    InvalidBookingError: 422,
}


def _http_error(exc: BookingError) -> HTTPException:
    return HTTPException(status_code=STATUS_FOR_ERROR.get(type(exc), 400), detail=str(exc))


@router.get("/availability")
def availability(
    service: BookingServiceDep,
    start: Annotated[AwareDatetime | None, Query(description="Default: now")] = None,
    end: Annotated[AwareDatetime | None, Query(description="Default: start + 1 hour")] = None,
    min_capacity: Annotated[int | None, Query(ge=1)] = None,
    state: RoomState | None = None,
) -> list[RoomAvailability]:
    """Which rooms are available, taken or ghosted in a time window."""
    try:
        return service.availability(start, end, min_capacity, state)
    except BookingError as exc:
        raise _http_error(exc) from exc


@router.get("")
def list_bookings(
    service: BookingServiceDep,
    room_id: str | None = None,
    booked_by: str | None = None,
    status: BookingLifecycle | None = None,
) -> list[BookingOut]:
    return service.list_bookings(room_id, booked_by, status)


@router.post("", status_code=201)
def create_booking(body: BookingCreate, service: BookingServiceDep) -> BookingOut:
    """Book a room. 409 if it is already taken during that time."""
    try:
        return service.create_booking(body)
    except BookingError as exc:
        raise _http_error(exc) from exc


@router.get("/{booking_id}")
def get_booking(booking_id: int, service: BookingServiceDep) -> BookingOut:
    try:
        return service.get_booking(booking_id)
    except BookingError as exc:
        raise _http_error(exc) from exc


@router.delete("/{booking_id}")
def cancel_booking(booking_id: int, service: BookingServiceDep) -> BookingOut:
    """Cancel a booking; the room becomes available again for that slot."""
    try:
        return service.cancel_booking(booking_id)
    except BookingError as exc:
        raise _http_error(exc) from exc


# --- Room board events (simulated XIAO ESP32-S3 Sense, docs/velxio-board.md) ---------
# The board decides; these endpoints record the decision. Token required.


@router.post("/{booking_id}/check-in", dependencies=[Depends(require_ingest_token)])
def check_in(booking_id: int, service: BookingServiceDep) -> BookingOut:
    """Someone is in the room (board button or presence). Idempotent.
    409 if the booking is not active or not running right now."""
    try:
        return service.check_in(booking_id)
    except BookingError as exc:
        raise _http_error(exc) from exc


@router.post("/{booking_id}/ghost", dependencies=[Depends(require_ingest_token)])
def mark_ghosted(booking_id: int, service: BookingServiceDep) -> BookingOut:
    """The room board saw nobody within the grace period: release the room.
    409 unless the booking is active, has started, has not ended and nobody checked in."""
    try:
        return service.mark_ghosted(booking_id)
    except BookingError as exc:
        raise _http_error(exc) from exc
