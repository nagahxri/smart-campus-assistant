from tests.conftest import TEST_INGEST_TOKEN


def test_demo_rooms_show_every_status(client):
    response = client.get("/api/v1/rooms")

    assert response.status_code == 200
    rooms = response.json()
    by_id = {r["room"]["id"]: r for r in rooms}
    assert [r["room"]["id"] for r in rooms] == ["LECH31", "SEMR01", "STUR01", "STUR02", "CLAB01"]
    assert by_id["LECH31"]["occupancy"] == "occupied"
    assert by_id["LECH31"]["room_status"] == "in_use"
    assert by_id["LECH31"]["booking_status"] == "booked"
    assert by_id["LECH31"]["occupancy_count"] == 32
    assert by_id["LECH31"]["occupancy_source"] == "Camera"
    assert by_id["LECH31"]["room"]["room_type"] == "Lecture hall"
    assert by_id["LECH31"]["room"]["inventory"][1] == {
        "name": "Microphone & sound system",
        "quantity": "1 set",
    }
    assert by_id["SEMR01"]["occupancy"] == "occupied"
    assert by_id["STUR01"]["occupancy"] == "free"
    assert by_id["STUR01"]["booking_status"] == "not_booked"
    assert by_id["STUR01"]["reason"] == ""
    assert by_id["STUR02"]["occupancy"] == "ghost_booking"
    assert by_id["STUR02"]["room_status"] == "reserved_not_in_use"
    assert by_id["STUR02"]["occupancy_count"] == 0
    assert by_id["STUR02"]["reason"] == "Booked, but no occupants detected yet."
    assert by_id["STUR02"]["live_occupancy"] == "free"
    assert by_id["STUR02"]["possible_no_show"] is False
    assert by_id["LECH31"]["live_occupancy"] == "occupied"
    assert by_id["CLAB01"]["occupancy_count"] == 15
    assert all(r["data_source"] == "simulated" for r in by_id.values())
    assert all("booking_source" not in r for r in rooms)


def test_unknown_room_returns_404(client):
    assert client.get("/api/v1/rooms/DOES-NOT-EXIST").status_code == 404


def test_simulator_control_changes_room_status(client):
    response = client.put("/api/v1/simulator/rooms/STUR02/presence", json={"value": 1.0})
    assert response.status_code == 200
    assert response.json()["source"] == "simulated"

    assert client.get("/api/v1/rooms/STUR02").json()["occupancy"] == "occupied"


def test_ingest_requires_valid_token(ingest_client):
    payload = {"room_id": "STUR02", "sensor_type": "presence", "value": 1.0}

    assert ingest_client.post("/api/v1/sensors/readings", json=payload).status_code == 401
    bad = ingest_client.post(
        "/api/v1/sensors/readings", json=payload, headers={"X-Ingest-Token": "wrong"}
    )
    assert bad.status_code == 401


def test_ingest_mode_without_bridge_reports_unknown(ingest_client):
    rooms = ingest_client.get("/api/v1/rooms").json()

    assert {r["occupancy"] for r in rooms} == {"unknown"}
    assert ingest_client.get("/api/v1/sensors/STUR02/presence").status_code == 503


def test_ingested_hardware_reading_drives_status(ingest_client):
    payload = {
        "room_id": "STUR02",
        "sensor_type": "presence",
        "value": 0.0,
        "device_id": "test-bridge",
    }

    response = ingest_client.post(
        "/api/v1/sensors/readings", json=payload, headers={"X-Ingest-Token": TEST_INGEST_TOKEN}
    )

    assert response.status_code == 201
    room = ingest_client.get("/api/v1/rooms/STUR02").json()
    assert room["occupancy"] == "ghost_booking"
    assert room["data_source"] == "hardware"


def test_simulator_control_is_disabled_in_ingest_mode(ingest_client):
    response = ingest_client.put("/api/v1/simulator/rooms/STUR02/presence", json={"value": 1.0})
    assert response.status_code == 409


def test_ingest_is_disabled_without_configured_token(tmp_path):
    from fastapi.testclient import TestClient

    from app.main import create_app
    from tests.conftest import make_settings

    app = create_app(make_settings(tmp_path, sensor_mode="ingest", ingest_token=""))
    with TestClient(app) as client:
        payload = {"room_id": "STUR02", "sensor_type": "presence", "value": 1.0}
        response = client.post(
            "/api/v1/sensors/readings", json=payload, headers={"X-Ingest-Token": ""}
        )
    assert response.status_code == 503
