"""The sensor adapter interface. The rest of the app depends ONLY on this.

Every data source (simulator, ingest bridge, future direct board link) is an
adapter that implements `SensorAdapter`. No other module may import
board-specific code.
"""

from abc import ABC, abstractmethod

from app.models.schemas import SensorReading, SensorType


class HardwareUnavailableError(RuntimeError):
    """The data source cannot provide a usable reading right now
    (disconnected, no fresh data, Live Lab session down, ...)."""


class SensorAdapter(ABC):
    #: Short identifier shown in /health and the UI.
    name: str = "base"

    @abstractmethod
    def read(self, room_id: str, sensor_type: SensorType) -> SensorReading:
        """Return the latest reading or raise HardwareUnavailableError.

        Must never fabricate a reading: an adapter that has no data raises.
        """
