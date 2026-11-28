"""Room board endpoints over HTTP: board view, check-in, ghost, simulated_board label."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import TEST_INGEST_TOKEN, make_settings

TOKEN = {"X-Ingest-Token": TEST_INGEST_TOKEN}


@pytest.fixture
def board_client(tmp_path) -> Iterator[TestClient]:
    """Configured like the Velxio demo: ingest mode, readings labelled simulated_board."""
    settings = make_settings(
        tmp_path,
        sensor_mode="ingest",
        ingest_source_label="simulated_board",
        ghost_grace_seconds=60,
        demo_seed_bookings=False,
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def book_now(client: TestClient, room_id: str = "STUR01", minutes_ago: int = 2) -> int:
    start = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    body = {
        "room_id": room_id,
        "booked_by": "lena",
        "title": "Exam prep",
        "start": start.isoformat(),
        "end": (start + timedelta(hours=1)).isoformat(),
    }
    response = client.post("/api/v1/bookings", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_board_view_shows_current_booking(board_client):
    booking_id = book_now(board_client)

    response = board_client.get("/api/v1/rooms/STUR01/board")

    assert response.status_code == 200
    body = response.json()
    assert body["room_name"] == "Study Room 1"
    assert body["booking_state"] == "taken"
    assert body["current_booking"]["id"] == booking_id
    assert body["current_booking"]["booked_by"] == "lena"
    assert body["checked_in"] is False
    assert body["seconds_until_ghost_release"] == 0  # started 2 min ago, grace 60 s
    assert body["next_booking"] is None


def test_board_view_unknown_room_is_404(board_client):
    assert board_client.get("/api/v1/rooms/NOPE/board").status_code == 404


def test_check_in_requires_token(board_client):
    booking_id = book_now(board_client)

    assert board_client.post(f"/api/v1/bookings/{booking_id}/check-in").status_code == 401
    wrong = {"X-Ingest-Token": "wrong"}
    response = board_client.post(f"/api/v1/bookings/{booking_id}/check-in", headers=wrong)
    assert response.status_code == 401


def test_check_in_is_idempotent_and_shows_on_board(board_client):
    booking_id = book_now(board_client)

    first = board_client.post(f"/api/v1/bookings/{booking_id}/check-in", headers=TOKEN)
    second = board_client.post(f"/api/v1/bookings/{booking_id}/check-in", headers=TOKEN)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["checked_in_at"] == second.json()["checked_in_at"]
    board = board_client.get("/api/v1/rooms/STUR01/board").json()
    assert board["checked_in"] is True
    assert board["seconds_until_ghost_release"] is None


def test_ghost_frees_the_room(board_client):
    booking_id = book_now(board_client)

    response = board_client.post(f"/api/v1/bookings/{booking_id}/ghost", headers=TOKEN)

    assert response.status_code == 200
    assert response.json()["status"] == "ghosted"
    assert response.json()["ghosted_at"] is not None
    board = board_client.get("/api/v1/rooms/STUR01/board").json()
    assert board["booking_state"] == "ghosted"
    assert board["current_booking"] is None
    room = board_client.get("/api/v1/rooms/STUR01").json()
    assert room["current_booking"] is None
    assert room["ghost_released_at"] is not None


def test_ghost_after_check_in_is_409(board_client):
    booking_id = book_now(board_client)
    board_client.post(f"/api/v1/bookings/{booking_id}/check-in", headers=TOKEN)

    response = board_client.post(f"/api/v1/bookings/{booking_id}/ghost", headers=TOKEN)

    assert response.status_code == 409
    assert "checked in" in response.json()["detail"]


def test_ghost_before_start_is_409(board_client):
    booking_id = book_now(board_client, minutes_ago=-30)  # starts in 30 min

    response = board_client.post(f"/api/v1/bookings/{booking_id}/ghost", headers=TOKEN)

    assert response.status_code == 409


def test_ghost_requires_token(board_client):
    booking_id = book_now(board_client)

    assert board_client.post(f"/api/v1/bookings/{booking_id}/ghost").status_code == 401
    assert board_client.get(f"/api/v1/bookings/{booking_id}").json()["status"] == "active"


def test_ghost_unknown_booking_is_404(board_client):
    assert board_client.post("/api/v1/bookings/999/ghost", headers=TOKEN).status_code == 404


def test_board_events_disabled_without_token(tmp_path):
    settings = make_settings(tmp_path, ingest_token="")
    with TestClient(create_app(settings)) as client:
        assert client.post("/api/v1/bookings/1/ghost", headers=TOKEN).status_code == 503


def test_ingested_reading_is_labelled_simulated_board(board_client):
    reading = {"room_id": "STUR01", "sensor_type": "presence", "value": 0.0, "device_id": "velxio"}

    response = board_client.post("/api/v1/sensors/readings", json=reading, headers=TOKEN)

    assert response.status_code == 201
    assert response.json()["source"] == "simulated_board"
    room = board_client.get("/api/v1/rooms/STUR01").json()
    assert room["data_source"] == "simulated_board"
    assert room["occupancy"] == "free"  # not booked, board sees nobody


def test_no_board_data_stays_unknown_even_after_ghost(board_client):
    booking_id = book_now(board_client)
    board_client.post(f"/api/v1/bookings/{booking_id}/ghost", headers=TOKEN)

    room = board_client.get("/api/v1/rooms/STUR01").json()

    assert room["occupancy"] == "unknown"  # released, but no presence data -> never "free"


def test_health_and_page_show_simulated_board(board_client):
    assert board_client.get("/health").json()["ingest_source"] == "simulated_board"
    page = board_client.get("/").text
    assert "Simulated board (Velxio)" in page
    assert "Hardware sensor data" not in page


def test_default_ingest_label_is_hardware(ingest_client):
    reading = {"room_id": "STUR01", "sensor_type": "presence", "value": 1.0}

    response = ingest_client.post("/api/v1/sensors/readings", json=reading, headers=TOKEN)

    assert response.json()["source"] == "hardware"


# --- live updates (long-poll) ---------------------------------------------------


def test_board_view_has_version_and_status_text(board_client):
    body = board_client.get("/api/v1/rooms/STUR01/board").json()

    assert len(body["version"]) == 12
    assert body["status_text"] == "No sensor data"  # ingest mode, board hasn't posted yet


def test_long_poll_with_outdated_version_answers_at_once(board_client):
    response = board_client.get("/api/v1/rooms/STUR01/board?wait=20&version=outdated")

    assert response.status_code == 200
    assert response.json()["version"] != "outdated"


def test_long_poll_without_changes_returns_same_version_after_wait(board_client):
    version = board_client.get("/api/v1/rooms/STUR01/board").json()["version"]

    response = board_client.get(f"/api/v1/rooms/STUR01/board?wait=1&version={version}")

    assert response.json()["version"] == version


def test_presence_reading_changes_board_version(board_client):
    before = board_client.get("/api/v1/rooms/STUR01/board").json()
    reading = {"room_id": "STUR01", "sensor_type": "presence", "value": 1.0}

    board_client.post("/api/v1/sensors/readings", json=reading, headers=TOKEN)

    after = board_client.get(f"/api/v1/rooms/STUR01/board?wait=5&version={before['version']}")
    assert after.json()["version"] != before["version"]
    assert after.json()["status_text"] == "Occupied, not booked"
    assert after.json()["data_source"] == "simulated_board"


def test_long_poll_wait_is_capped(board_client):
    assert board_client.get("/api/v1/rooms/STUR01/board?wait=60").status_code == 422
