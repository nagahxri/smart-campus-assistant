import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_sensor_adapter, get_settings_dep
from app.core.config import Settings
from app.hardware.base import HardwareUnavailableError, SensorAdapter
from app.hardware.factory import find_adapter
from app.hardware.ingest import IngestSensorAdapter
from app.hardware.simulated import SimulatedSensorAdapter
from app.models.schemas import SensorReading, SensorReadingIn, SensorType

router = APIRouter(prefix="/api/v1", tags=["sensors"])

SensorsDep = Annotated[SensorAdapter, Depends(get_sensor_adapter)]


@router.get("/sensors/{room_id}/presence")
def read_presence(room_id: str, sensors: SensorsDep) -> SensorReading:
    try:
        return sensors.read(room_id, SensorType.PRESENCE)
    except HardwareUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def require_ingest_token(
    settings: Annotated[Settings, Depends(get_settings_dep)],
    x_ingest_token: Annotated[str | None, Header()] = None,
) -> None:
    if not settings.ingest_token:
        raise HTTPException(status_code=503, detail="Ingest disabled: INGEST_TOKEN is not set")
    if not x_ingest_token or not secrets.compare_digest(
        x_ingest_token.encode(), settings.ingest_token.encode()
    ):
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Token")


@router.post(
    "/sensors/readings",
    status_code=201,
    dependencies=[Depends(require_ingest_token)],
)
def ingest_reading(payload: SensorReadingIn, sensors: SensorsDep) -> SensorReading:
    """Entry point for the hardware bridge (see docs/hardware-integration.md)."""
    ingest = find_adapter(sensors, IngestSensorAdapter)
    if ingest is None:
        raise HTTPException(status_code=409, detail="SENSOR_MODE is not 'ingest'")
    return ingest.ingest(payload)


class SimulatedPresence(BaseModel):
    value: float = Field(ge=0.0, le=1.0)


@router.put("/simulator/rooms/{room_id}/presence")
def set_simulated_presence(
    room_id: str, body: SimulatedPresence, sensors: SensorsDep
) -> SensorReading:
    """Demo control: change a SIMULATED signal. Disabled when not simulating."""
    simulator = find_adapter(sensors, SimulatedSensorAdapter)
    if simulator is None:
        raise HTTPException(status_code=409, detail="Simulator is not active")
    simulator.set_presence(room_id, body.value)
    return simulator.read(room_id, SensorType.PRESENCE)
