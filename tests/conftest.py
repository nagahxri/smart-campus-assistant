"""Shared fixtures. Every test gets its own temporary SQLite database and
never touches real hardware, the network, or your local .env."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

TEST_INGEST_TOKEN = "test-token"  # noqa: S105 - test-only value


def make_settings(tmp_path, **overrides) -> Settings:
    values = {
        "app_env": "test",
        "database_path": tmp_path / "test.db",
        "sensor_mode": "simulated",
        "ai_provider": "rule_based",
        "ingest_token": TEST_INGEST_TOKEN,
        # Most tests rely on the fake demo bookings (catalog rooms marked booked are booked now).
        "demo_seed_bookings": True,
    }
    values.update(overrides)
    # _env_file=None: ignore the developer's .env so tests are reproducible.
    return Settings(_env_file=None, **values)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def client(settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def ingest_client(tmp_path) -> Iterator[TestClient]:
    """App in SENSOR_MODE=ingest with no hardware bridge connected."""
    with TestClient(create_app(make_settings(tmp_path, sensor_mode="ingest"))) as test_client:
        yield test_client
