from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from app.api.deps import get_sensor_adapter, get_settings_dep
from app.core.config import PROJECT_ROOT, Settings
from app.hardware.base import SensorAdapter
from app.hardware.factory import ingest_source
from app.models.schemas import MAX_BOOKING_HOURS

router = APIRouter(include_in_schema=False)

STATIC_DIR = PROJECT_ROOT / "app" / "static"
ASSETS = (STATIC_DIR / "js" / "app.js", STATIC_DIR / "css" / "style.css")


def asset_version() -> str:
    """Changes whenever app.js or style.css changes. Appended to their URLs (?v=...)
    so browsers never keep running an old cached script after an update."""
    return str(max(int(path.stat().st_mtime) for path in ASSETS if path.exists()))


@router.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    sensors: Annotated[SensorAdapter, Depends(get_sensor_adapter)],
) -> HTMLResponse:
    return request.app.state.templates.TemplateResponse(
        request,
        "index.html",
        {
            "app_name": settings.app_name,
            "sensor_mode": sensors.name,
            "ingest_source": str(ingest_source(sensors) or ""),
            "timezone": settings.timezone,
            "page": "rooms",
            "asset_version": asset_version(),
            "max_booking_hours": MAX_BOOKING_HOURS,
        },
    )


@router.get("/lost-found", response_class=HTMLResponse)
def lost_found(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    sensors: Annotated[SensorAdapter, Depends(get_sensor_adapter)],
) -> HTMLResponse:
    return request.app.state.templates.TemplateResponse(
        request,
        "lost_found.html",
        {
            "app_name": settings.app_name,
            "sensor_mode": sensors.name,
            "ingest_source": str(ingest_source(sensors) or ""),
            "timezone": settings.timezone,
            "page": "lost-found",
            "asset_version": asset_version(),
        },
    )
