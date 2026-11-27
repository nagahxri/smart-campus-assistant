"""Simulated sensor signals for development and demos without the board.

Every reading this adapter returns is labelled `source="simulated"`.
"""

import random
from datetime import UTC, datetime

from app.hardware.base import HardwareUnavailableError, SensorAdapter
from app.models.schemas import DataSource, SensorReading, SensorType

# Default simulated presence per room, chosen to show each status in the demo.
DEFAULT_PRESENCE: dict[str, float] = {
    "HS-101": 0.0,  # booked but empty -> ghost booking
    "SR-102": 0.0,  # free and empty
    "LAB-103": 1.0,  # booked and occupied
    "SR-104": 1.0,  # not booked but someone is there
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
