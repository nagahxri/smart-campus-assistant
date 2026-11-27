import pytest

from app.hardware.base import HardwareUnavailableError
from app.hardware.simulated import SimulatedSensorAdapter
from app.models.schemas import DataSource, SensorType


def test_simulated_reading_is_labelled_simulated():
    adapter = SimulatedSensorAdapter(presence={"R1": 1.0})

    reading = adapter.read("R1", SensorType.PRESENCE)

    assert reading.source is DataSource.SIMULATED
    assert reading.value == 1.0
    assert reading.timestamp.tzinfo is not None


def test_set_presence_changes_value_and_clamps():
    adapter = SimulatedSensorAdapter(presence={"R1": 0.0})

    adapter.set_presence("R1", 5.0)

    assert adapter.read("R1", SensorType.PRESENCE).value == 1.0


def test_unknown_room_raises_instead_of_inventing_data():
    adapter = SimulatedSensorAdapter(presence={})

    with pytest.raises(HardwareUnavailableError):
        adapter.read("NOPE", SensorType.PRESENCE)


def test_noise_is_reproducible_with_seed():
    a = SimulatedSensorAdapter(presence={"R1": 0.5}, noise=0.2, seed=42)
    b = SimulatedSensorAdapter(presence={"R1": 0.5}, noise=0.2, seed=42)

    assert a.read("R1", SensorType.PRESENCE).value == b.read("R1", SensorType.PRESENCE).value
