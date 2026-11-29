"""Builds the configured sensor adapter. Switch with SENSOR_MODE in .env."""

import logging

from app.core.config import Settings
from app.hardware.base import HardwareUnavailableError, SensorAdapter
from app.hardware.ingest import IngestSensorAdapter
from app.hardware.simulated import SimulatedSensorAdapter
from app.models.schemas import DataSource, SensorReading, SensorType

logger = logging.getLogger(__name__)


class FallbackSensorAdapter(SensorAdapter):
    """Tries the primary adapter, then the fallback. The returned reading keeps
    its own `source`, so fallback data is still visibly labelled simulated."""

    def __init__(self, primary: SensorAdapter, fallback: SensorAdapter) -> None:
        self.primary = primary
        self.fallback = fallback
        self.name = f"{primary.name}+{fallback.name}-fallback"

    def read(self, room_id: str, sensor_type: SensorType) -> SensorReading:
        try:
            return self.primary.read(room_id, sensor_type)
        except HardwareUnavailableError as exc:
            logger.warning("Primary sensor unavailable (%s); using fallback", exc)
            return self.fallback.read(room_id, sensor_type)


def build_sensor_adapter(settings: Settings) -> SensorAdapter:
    if settings.sensor_mode == "simulated":
        return SimulatedSensorAdapter()
    ingest = IngestSensorAdapter(
        stale_after_seconds=settings.sensor_stale_after_seconds,
        source=DataSource(settings.ingest_source_label),
    )
    if settings.sensor_fallback_to_simulation:
        return FallbackSensorAdapter(ingest, SimulatedSensorAdapter())
    return ingest


def ingest_source(adapter: SensorAdapter) -> DataSource | None:
    """Label of pushed readings, or None when nothing is pushed (pure simulation)."""
    ingest = find_adapter(adapter, IngestSensorAdapter)
    return ingest.source if ingest else None


def find_adapter[T: SensorAdapter](adapter: SensorAdapter, kind: type[T]) -> T | None:
    """Return the adapter of the given kind, looking inside a fallback wrapper."""
    if isinstance(adapter, kind):
        return adapter
    if isinstance(adapter, FallbackSensorAdapter):
        return find_adapter(adapter.primary, kind) or find_adapter(adapter.fallback, kind)
    return None
