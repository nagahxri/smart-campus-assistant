from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from app.api.deps import get_sensor_adapter, get_settings_dep
from app.core.config import Settings
from app.hardware.base import SensorAdapter

router = APIRouter(include_in_schema=False)


@router.get("/", response_class=HTMLResponse)
def index(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings_dep)],
    sensors: Annotated[SensorAdapter, Depends(get_sensor_adapter)],
) -> HTMLResponse:
    return request.app.state.templates.TemplateResponse(
        request,
        "index.html",
        {"app_name": settings.app_name, "sensor_mode": sensors.name, "timezone": settings.timezone},
    )
