"""Application entry point.

Run with:  uv run uvicorn app.main:create_app --factory --reload
(or use scripts/run.sh / scripts/run.ps1). The factory pattern means importing
this module has no side effects - tests build their own app with create_app().
"""

import logging
from datetime import timedelta

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import __version__
from app.ai.factory import build_assistant
from app.api import assistant, bookings, health, lost_found, pages, rooms, sensors
from app.core.config import PROJECT_ROOT, Settings, get_settings
from app.core.logging import configure_logging
from app.hardware.factory import build_sensor_adapter
from app.services.board import BoardService
from app.services.bookings import BookingService
from app.services.changes import ChangeNotifier
from app.services.repository import RoomRepository
from app.services.rooms import RoomService

logger = logging.getLogger(__name__)
APP_DIR = PROJECT_ROOT / "app"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the app. Tests pass their own Settings (e.g. a temp database)."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    repository = RoomRepository(settings.resolved_database_path)
    repository.init_schema()
    repository.seed_demo_data(refresh_bookings=settings.demo_seed_bookings)

    sensor_adapter = build_sensor_adapter(settings)
    app = FastAPI(title=settings.app_name, version=__version__)
    app.state.settings = settings
    app.state.sensor_adapter = sensor_adapter
    app.state.room_service = RoomService(
        repository,
        sensor_adapter,
        settings.presence_threshold,
        timedelta(minutes=settings.no_show_grace_minutes),
    )
    app.state.change_notifier = ChangeNotifier()
    app.state.booking_service = BookingService(
        settings.resolved_database_path, on_change=app.state.change_notifier.notify
    )
    app.state.board_service = BoardService(
        app.state.booking_service,
        settings.ghost_grace_seconds,
        settings.timezone,
        rooms=app.state.room_service,
        notifier=app.state.change_notifier,
    )
    app.state.assistant = build_assistant(settings)
    app.state.templates = Jinja2Templates(directory=APP_DIR / "templates")

    app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")
    for module in (health, rooms, bookings, sensors, assistant, lost_found, pages):
        app.include_router(module.router)

    logger.info(
        "Started: sensors=%s assistant=%s db=%s",
        sensor_adapter.name,
        app.state.assistant.name,
        settings.resolved_database_path,
    )
    return app
