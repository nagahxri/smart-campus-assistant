from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_change_notifier, get_sensor_adapter, require_ingest_token
from app.hardware.base import HardwareUnavailableError, SensorAdapter
from app.hardware.factory import find_adapter
from app.hardware.ingest import IngestSensorAdapter
from app.hardware.simulated import SimulatedSensorAdapter
from app.models.schemas import SensorReading, SensorReadingIn, SensorType
from app.services.changes import ChangeNotifier

router = APIRouter(prefix="/api/v1", tags=["sensors"])

SensorsDep = Annotated[SensorAdapter, Depends(get_sensor_adapter)]
NotifierDep = Annotated[ChangeNotifier, Depends(get_change_notifier)]


@router.get("/sensors/{room_id}/presence")
def read_presence(room_id: str, sensors: SensorsDep) -> SensorReading:
    try:
        return sensors.read(room_id, SensorType.PRESENCE)
    except HardwareUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/sensors/readings", status_code=201, dependencies=[Depends(require_ingest_token)])
def ingest_reading(
    payload: SensorReadingIn, sensors: SensorsDep, notifier: NotifierDep
) -> SensorReading:
    """Entry point for the hardware bridge / room board (docs/hardware-integration.md).
    Stored with source INGEST_SOURCE_LABEL ("hardware" or "simulated_board")."""
    ingest = find_adapter(sensors, IngestSensorAdapter)
    if ingest is None:
        raise HTTPException(status_code=409, detail="SENSOR_MODE is not 'ingest'")
    reading = ingest.ingest(payload)
    notifier.notify()  # wake long-polling room boards
    return reading


class SimulatedPresence(BaseModel):
    value: float = Field(ge=0.0, le=1.0)


@router.put("/simulator/rooms/{room_id}/presence")
def set_simulated_presence(
    room_id: str, body: SimulatedPresence, sensors: SensorsDep, notifier: NotifierDep
) -> SensorReading:
    """Demo control: change a SIMULATED signal. Disabled when not simulating."""
    simulator = find_adapter(sensors, SimulatedSensorAdapter)
    if simulator is None:
        raise HTTPException(status_code=409, detail="Simulator is not active")
    simulator.set_presence(room_id, body.value)
    notifier.notify()
    return simulator.read(room_id, SensorType.PRESENCE)
