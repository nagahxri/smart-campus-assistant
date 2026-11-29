"""Readings pushed in by an external hardware bridge.

This is deliberately protocol-neutral: we do NOT yet know how data leaves the
PSoC Edge E84 / Infineon Live Lab (serial log, web console, network, ...).
Whatever that turns out to be, a small bridge script forwards each reading to
POST /api/v1/sensors/readings, and this adapter serves the latest one.
See docs/hardware-integration.md.
"""

import threading
from datetime import UTC, datetime, timedelta

from app.hardware.base import HardwareUnavailableError, SensorAdapter
from app.models.schemas import DataSource, SensorReading, SensorReadingIn, SensorType


class IngestSensorAdapter(SensorAdapter):
    name = "ingest"

    def __init__(
        self, stale_after_seconds: int = 120, source: DataSource = DataSource.HARDWARE
    ) -> None:
        self.source = source
        self._stale_after = timedelta(seconds=stale_after_seconds)
        self._latest: dict[tuple[str, SensorType], SensorReading] = {}
        self._lock = threading.Lock()

    def ingest(self, payload: SensorReadingIn) -> SensorReading:
        reading = SensorReading(
            room_id=payload.room_id,
            sensor_type=payload.sensor_type,
            value=payload.value,
            unit=payload.unit,
            device_id=payload.device_id,
            source=self.source,
            timestamp=payload.timestamp or datetime.now(UTC),
        )
        with self._lock:
            self._latest[(reading.room_id, reading.sensor_type)] = reading
        return reading

    def read(self, room_id: str, sensor_type: SensorType) -> SensorReading:
        with self._lock:
            reading = self._latest.get((room_id, sensor_type))
        if reading is None:
            raise HardwareUnavailableError(f"no pushed {sensor_type} reading for {room_id} yet")
        timestamp = reading.timestamp
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=UTC)
        if datetime.now(UTC) - timestamp > self._stale_after:
            raise HardwareUnavailableError(f"pushed reading for {room_id} is stale")
        return reading
