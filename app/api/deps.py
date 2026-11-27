"""FastAPI dependencies. Services live on `app.state`, created in app.main."""

from fastapi import Request

from app.ai.base import Assistant
from app.core.config import Settings
from app.hardware.base import SensorAdapter
from app.services.bookings import BookingService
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
