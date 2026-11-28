from typing import Annotated

from fastapi import APIRouter, Depends

from app import __version__
from app.ai.base import Assistant
from app.api.deps import get_assistant, get_sensor_adapter, get_settings_dep
from app.core.config import Settings
from app.hardware.base import SensorAdapter
from app.hardware.factory import ingest_source

router = APIRouter(tags=["health"])


@router.get("/health")
def health(
    settings: Annotated[Settings, Depends(get_settings_dep)],
    sensors: Annotated[SensorAdapter, Depends(get_sensor_adapter)],
    assistant: Annotated[Assistant, Depends(get_assistant)],
) -> dict[str, str]:
    return {
        "status": "ok",
        "version": __version__,
        "environment": settings.app_env,
        "sensor_mode": sensors.name,
        "assistant": assistant.name,
        # Label of ingested readings: "hardware", "simulated_board" or "" (not ingesting).
        "ingest_source": str(ingest_source(sensors) or ""),
    }
