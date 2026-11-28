"""Real use (DEMO_SEED_BOOKINGS off): only bookings people make are stored, and they
survive a server restart / reload. Each `create_app` below is one server start on
the same SQLite file."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import make_settings


def start_server(tmp_path, demo: bool = False) -> TestClient:
    return TestClient(create_app(make_settings(tmp_path, demo_seed_bookings=demo)))


def book(client: TestClient, room_id: str = "SR-104") -> dict:
    start = datetime.now(UTC) + timedelta(hours=1)
    body = {
        "room_id": room_id,
        "booked_by": "lena",
        "start": start.isoformat(),
        "end": (start + timedelta(hours=1)).isoformat(),
    }
    response = client.post("/api/v1/bookings", json=body)
    assert response.status_code == 201
    return response.json()


def all_bookings(client: TestClient) -> list[dict]:
    return client.get("/api/v1/bookings").json()


def test_demo_bookings_are_off_by_default():
    assert Settings(_env_file=None).demo_seed_bookings is False


def test_fresh_database_has_rooms_but_no_fake_bookings(tmp_path):
    with start_server(tmp_path) as client:
        assert all_bookings(client) == []
        assert len(client.get("/api/v1/rooms").json()) > 0
        assert {r["state"] for r in client.get("/api/v1/bookings/availability").json()} == {
            "available"
        }


def test_booking_survives_restart(tmp_path):
    with start_server(tmp_path) as client:
        created = book(client)

    with start_server(tmp_path) as client:
        assert all_bookings(client) == [created]


def test_cancellation_survives_restart(tmp_path):
    with start_server(tmp_path) as client:
        booking_id = book(client)["id"]
        client.delete(f"/api/v1/bookings/{booking_id}")

    with start_server(tmp_path) as client:
        assert client.get(f"/api/v1/bookings/{booking_id}").json()["status"] == "cancelled"


def test_switching_demo_off_removes_fake_bookings_but_keeps_real_ones(tmp_path):
    with start_server(tmp_path, demo=True) as client:
        real = book(client)
        assert len(all_bookings(client)) > 1  # fake demo bookings + the real one

    with start_server(tmp_path, demo=False) as client:
        assert all_bookings(client) == [real]
