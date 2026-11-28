"""FastAPI dependencies. Services live on `app.state`, created in app.main."""

import secrets
from typing import Annotated

from fastapi import Header, HTTPException, Request

from app.ai.base import Assistant
from app.core.config import Settings
from app.hardware.base import SensorAdapter
from app.services.board import BoardService
from app.services.bookings import BookingService
from app.services.changes import ChangeNotifier
from app.services.rooms import RoomService


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_room_service(request: Request) -> RoomService:
    return request.app.state.room_service


def get_booking_service(request: Request) -> BookingService:
    return request.app.state.booking_service


def get_sensor_adapter(request: Request) -> SensorAdapter:
    return request.app.state.sensor_adapter


def get_assistant(request: Request) -> Assistant:
    return request.app.state.assistant


def get_change_notifier(request: Request) -> ChangeNotifier:
    return request.app.state.change_notifier


def get_board_service(request: Request) -> BoardService:
    return request.app.state.board_service


def require_ingest_token(
    request: Request, x_ingest_token: Annotated[str | None, Header()] = None
) -> None:
    """Writes from the hardware bridge / room board must send X-Ingest-Token.
    Empty INGEST_TOKEN means the feature is disabled, never "allow all"."""
    expected = request.app.state.settings.ingest_token
    if not expected:
        raise HTTPException(status_code=503, detail="Ingest disabled: INGEST_TOKEN is not set")
    if not x_ingest_token or not secrets.compare_digest(x_ingest_token, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")
