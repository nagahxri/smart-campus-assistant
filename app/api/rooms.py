from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_board_service, get_room_service
from app.models.schemas import BoardView, RoomStatus
from app.services.board import MAX_BOARD_WAIT_SECONDS, BoardService
from app.services.bookings import RoomNotFoundError
from app.services.rooms import RoomService

router = APIRouter(prefix="/api/v1/rooms", tags=["rooms"])

RoomServiceDep = Annotated[RoomService, Depends(get_room_service)]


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
def get_board(
    room_id: str,
    service: Annotated[BoardService, Depends(get_board_service)],
    wait: Annotated[int, Query(ge=0, le=MAX_BOARD_WAIT_SECONDS)] = 0,
    version: Annotated[str | None, Query(max_length=64)] = None,
) -> BoardView:
    """Small, flat view for the room board's display (docs/velxio-board.md).

    Long-poll: with ?wait=N&version=V the request is held until the room's view no
    longer matches V (answered at once) or N seconds pass (same view returned)."""
    try:
        return service.wait_for_change(room_id, version, wait)
    except RoomNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
