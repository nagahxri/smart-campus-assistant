"""Simulated sensor signals for development and demos without the board.

Every reading this adapter returns is labelled `source="simulated"`.
"""

import random
from datetime import UTC, datetime

from app.hardware.base import HardwareUnavailableError, SensorAdapter
from app.models.schemas import DataSource, SensorReading, SensorType

# Binary presence for the sample rooms. People counts live in the room catalog
# and are not derived from these values. Keep the ids in sync with room_catalog.
DEFAULT_PRESENCE: dict[str, float] = {
    "LECH31": 1.0,  # booked and someone there -> in use
    "SEMR01": 1.0,  # booked and someone there -> in use
    "STUR01": 0.0,  # not booked and empty -> free
    "STUR02": 0.0,  # booked but empty -> reserved, not in use
    "CLAB01": 1.0,  # booked and someone there -> in use
}


class SimulatedSensorAdapter(SensorAdapter):
    name = "simulated"

    def __init__(
        self, presence: dict[str, float] | None = None, noise: float = 0.0, seed: int | None = None
    ) -> None:
        self._presence = dict(DEFAULT_PRESENCE if presence is None else presence)
        self._noise = noise
        self._rng = random.Random(seed)  # noqa: S311 - not used for security

    def set_presence(self, room_id: str, value: float) -> None:
        """Change a simulated value (used by the demo control endpoint)."""
        self._presence[room_id] = max(0.0, min(1.0, value))

    def read(self, room_id: str, sensor_type: SensorType) -> SensorReading:
        if sensor_type is not SensorType.PRESENCE or room_id not in self._presence:
            raise HardwareUnavailableError(f"no simulated {sensor_type} signal for {room_id}")
        value = self._presence[room_id]
        if self._noise:
            value = max(0.0, min(1.0, value + self._rng.uniform(-self._noise, self._noise)))
        return SensorReading(
            room_id=room_id,
            sensor_type=sensor_type,
            value=value,
            source=DataSource.SIMULATED,
            device_id="simulator",
            timestamp=datetime.now(UTC),
        )
