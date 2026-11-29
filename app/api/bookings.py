"""Booking endpoints. Each handler only translates HTTP <-> BookingService;
the rules and the SQL live in app/services/bookings.py."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import AwareDatetime

from app.api.deps import get_booking_service, require_ingest_token
from app.models.schemas import (
    BelongingsReport,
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


# --- Room board (X-Ingest-Token). The board decides; these only record. --------


@router.post("/{booking_id}/ghost", dependencies=[Depends(require_ingest_token)])
def mark_ghosted(booking_id: int, service: BookingServiceDep) -> BookingOut:
    """Board: nobody moved in the room for 20 minutes after the start -> release it.
    409 unless the booking is active and running."""
    try:
        return service.mark_ghosted(booking_id)
    except BookingError as exc:
        raise _http_error(exc) from exc


@router.post("/{booking_id}/belongings", dependencies=[Depends(require_ingest_token)])
def report_belongings(
    booking_id: int, body: BelongingsReport, service: BookingServiceDep
) -> BookingOut:
    """Board: an object is still in the room after the booking ended (left=true),
    or it is gone again (left=false). 409 if the booking has not ended or was cancelled."""
    try:
        return service.report_belongings(booking_id, body.left)
    except BookingError as exc:
        raise _http_error(exc) from exc
