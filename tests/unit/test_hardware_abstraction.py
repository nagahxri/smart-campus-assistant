"""The app must work with no physical board: these tests use no hardware."""

from datetime import UTC, datetime, timedelta

import pytest

from app.hardware.base import HardwareUnavailableError
from app.hardware.factory import FallbackSensorAdapter, build_sensor_adapter
from app.hardware.ingest import IngestSensorAdapter
from app.hardware.simulated import SimulatedSensorAdapter
from app.models.schemas import DataSource, SensorReadingIn, SensorType
from tests.conftest import make_settings


def test_factory_builds_simulator_by_default(tmp_path):
    adapter = build_sensor_adapter(make_settings(tmp_path))
    assert isinstance(adapter, SimulatedSensorAdapter)


def test_factory_builds_ingest_with_optional_fallback(tmp_path):
    plain = build_sensor_adapter(make_settings(tmp_path, sensor_mode="ingest"))
    wrapped = build_sensor_adapter(
        make_settings(tmp_path, sensor_mode="ingest", sensor_fallback_to_simulation=True)
    )
    assert isinstance(plain, IngestSensorAdapter)
    assert isinstance(wrapped, FallbackSensorAdapter)


def test_ingest_without_data_raises_unavailable():
    with pytest.raises(HardwareUnavailableError):
        IngestSensorAdapter().read("HS-101", SensorType.PRESENCE)


def test_ingested_reading_is_labelled_hardware():
    adapter = IngestSensorAdapter()
    adapter.ingest(SensorReadingIn(room_id="HS-101", sensor_type="presence", value=1.0))

    reading = adapter.read("HS-101", SensorType.PRESENCE)

    assert reading.source is DataSource.HARDWARE


def test_stale_ingested_reading_is_rejected():
    adapter = IngestSensorAdapter(stale_after_seconds=60)
    old = datetime.now(UTC) - timedelta(minutes=5)
    adapter.ingest(SensorReadingIn(room_id="R1", sensor_type="presence", value=1.0, timestamp=old))

    with pytest.raises(HardwareUnavailableError):
        adapter.read("R1", SensorType.PRESENCE)


def test_fallback_keeps_simulated_label():
    adapter = FallbackSensorAdapter(IngestSensorAdapter(), SimulatedSensorAdapter({"R1": 0.0}))

    reading = adapter.read("R1", SensorType.PRESENCE)

    assert reading.source is DataSource.SIMULATED
