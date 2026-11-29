from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_booking_service, get_room_service
from app.models.schemas import BoardView, RoomStatus
from app.services.board import build_board_view
from app.services.bookings import BookingService, RoomNotFoundError
from app.services.rooms import RoomService

router = APIRouter(prefix="/api/v1/rooms", tags=["rooms"])

RoomServiceDep = Annotated[RoomService, Depends(get_room_service)]
BookingServiceDep = Annotated[BookingService, Depends(get_booking_service)]


@router.get("")
def list_rooms(service: RoomServiceDep) -> list[RoomStatus]:
    return service.list_statuses()


@router.get("/{room_id}")
def get_room(room_id: str, service: RoomServiceDep) -> RoomStatus:
    status = service.get_status(room_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"Room '{room_id}' not found")
    return status


@router.get("/{room_id}/board")
def board_view(room_id: str, bookings: BookingServiceDep) -> BoardView:
    """What the room board polls: current and previous booking, with timings."""
    try:
        return build_board_view(bookings, room_id)
    except RoomNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
