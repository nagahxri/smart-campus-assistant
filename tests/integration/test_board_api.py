"""HTTP behaviour of the room board endpoints (board view, ghost, belongings)."""

import sqlite3
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import TEST_INGEST_TOKEN, make_settings

TOKEN = {"X-Ingest-Token": TEST_INGEST_TOKEN}
ROOM = "STUR01"  # has no demo booking


def create_booking(client, minutes_from_now: int = 0, length: int = 60) -> dict:
    start = datetime.now(UTC) + timedelta(minutes=minutes_from_now)
    body = {
        "room_id": ROOM,
        "booked_by": "lena",
        "title": "Group work",
        "start": start.isoformat(),
        "end": (start + timedelta(minutes=length)).isoformat(),
    }
    response = client.post("/api/v1/bookings", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def move_into_past(client, booking_id: int) -> None:
    """Test-only: make a booking end 2 minutes ago (the API refuses past bookings)."""
    end = datetime.now(UTC) - timedelta(minutes=2)
    with sqlite3.connect(client.app.state.settings.resolved_database_path) as conn:
        conn.execute(
            "UPDATE bookings SET start_utc = ?, end_utc = ? WHERE id = ?",
            ((end - timedelta(hours=1)).isoformat(), end.isoformat(), booking_id),
        )


def test_board_view_shows_running_booking(client):
    booking = create_booking(client, minutes_from_now=-5)

    view = client.get(f"/api/v1/rooms/{ROOM}/board").json()

    assert view["current_booking_id"] == booking["id"]
    assert 295 <= view["seconds_since_start"] <= 305


def test_board_view_unknown_room_is_404(client):
    assert client.get("/api/v1/rooms/NOPE/board").status_code == 404


def test_board_calls_need_the_ingest_token(client):
    booking = create_booking(client, minutes_from_now=-5)

    missing = client.post(f"/api/v1/bookings/{booking['id']}/ghost")
    wrong = client.post(
        f"/api/v1/bookings/{booking['id']}/ghost", headers={"X-Ingest-Token": "nope"}
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401


def test_board_calls_disabled_without_token_configured(tmp_path):
    with TestClient(create_app(make_settings(tmp_path, ingest_token=""))) as client:
        response = client.post("/api/v1/bookings/1/ghost", headers=TOKEN)

    assert response.status_code == 503


def test_ghost_releases_the_room(client):
    booking = create_booking(client, minutes_from_now=-25)

    response = client.post(f"/api/v1/bookings/{booking['id']}/ghost", headers=TOKEN)
    room = client.get(f"/api/v1/rooms/{ROOM}").json()

    assert response.status_code == 200
    assert response.json()["status"] == "ghosted"
    assert room["current_booking"] is None


def test_ghost_of_future_booking_is_409(client):
    booking = create_booking(client, minutes_from_now=30)

    response = client.post(f"/api/v1/bookings/{booking['id']}/ghost", headers=TOKEN)

    assert response.status_code == 409
    assert "has not started yet" in response.json()["detail"]


def test_ghost_of_unknown_booking_is_404(client):
    assert client.post("/api/v1/bookings/99999/ghost", headers=TOKEN).status_code == 404


def test_belongings_before_end_is_409(client):
    booking = create_booking(client, minutes_from_now=-5)

    response = client.post(
        f"/api/v1/bookings/{booking['id']}/belongings", json={"left": True}, headers=TOKEN
    )

    assert response.status_code == 409


def test_left_belongings_flag_room_until_cleared(client):
    booking = create_booking(client, minutes_from_now=-5)
    move_into_past(client, booking["id"])
    url = f"/api/v1/bookings/{booking['id']}/belongings"

    client.post(url, json={"left": True}, headers=TOKEN)
    flagged = client.get(f"/api/v1/rooms/{ROOM}").json()
    view = client.get(f"/api/v1/rooms/{ROOM}/board").json()
    client.post(url, json={"left": False}, headers=TOKEN)
    cleared = client.get(f"/api/v1/rooms/{ROOM}").json()

    assert flagged["belongings_left"] is True
    assert flagged["belongings_booking"]["title"] == "Group work"
    assert view["previous_booking_id"] == booking["id"]
    assert view["previous_belongings_left"] is True
    assert cleared["belongings_left"] is False


def test_board_readings_are_labelled_simulated_board(tmp_path):
    settings = make_settings(tmp_path, sensor_mode="ingest", ingest_source_label="simulated_board")
    reading = {"room_id": ROOM, "sensor_type": "presence", "value": 1.0}
    with TestClient(create_app(settings)) as client:
        posted = client.post("/api/v1/sensors/readings", json=reading, headers=TOKEN)
        room = client.get(f"/api/v1/rooms/{ROOM}").json()
        page = client.get("/").text

    assert posted.json()["source"] == "simulated_board"
    assert room["data_source"] == "simulated_board"
    assert "Simulated board (Velxio)" in page
    assert "Hardware sensor data" not in page
