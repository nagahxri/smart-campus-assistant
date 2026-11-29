"""Relay one simulated Velxio event to FastAPI using a temporary test database."""

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import TEST_INGEST_TOKEN, make_settings

BASE = "/api/v1/bookings"
FRAME = re.compile(r"GHOST booking_key=([0-9]+) empty_ms=([0-9]+) source=simulated")


def expect(response, status):
    if response.status_code != status:
        raise SystemExit(f"Expected HTTP {status}, got {response.status_code}: {response.text}")
    return response.json()


def read_event(booking_id):
    while True:
        try:
            line = input("Paste one new GHOST line: ").strip()
        except EOFError:
            raise SystemExit("No matching GHOST line received.") from None
        match = FRAME.fullmatch(line)
        if match:
            key, empty_ms = map(int, match.groups())
            if key == booking_id and empty_ms >= 30000:
                return empty_ms
        print(f"Expected booking_key={booking_id}, empty_ms >= 30000, source=simulated.")


def run(client):
    now = datetime.now(UTC)
    body = {
        "room_id": "STUR01",
        "booked_by": "velxio-demo",
        "start": now.isoformat(),
        "end": (now + timedelta(minutes=20)).isoformat(),
    }
    booking = expect(client.post(BASE, json=body), 201)
    booking_id = booking["id"]
    url = f"{BASE}/{booking_id}"
    print(f"In Velxio, send BOOK {booking_id}, then ABSENT.")
    empty_ms = read_event(booking_id)

    payload = {
        "event_id": str(uuid4()),
        "room_id": booking["room_id"],
        "device_id": "xiao-esp32s3-sense-velxio",
        "empty_seconds": empty_ms // 1000,
        "source": "simulated",
    }
    headers = {"X-Ingest-Token": TEST_INGEST_TOKEN}

    saved = expect(client.post(f"{url}/ghost", json=payload, headers=headers), 201)
    print(f"POST /ghost -> 201; event_id={saved['event_id']}")

    replay = expect(client.post(f"{url}/ghost", json=payload, headers=headers), 200)
    if replay != saved:
        raise SystemExit("Replay did not return the original event.")
    print("Replay -> 200; same event")

    stored = expect(client.get(url), 200)
    if stored["status"] != "active" or stored["no_show_event"] != saved:
        raise SystemExit(f"Unexpected booking response: {stored}")
    print("GET booking -> 200; event saved, booking still active")

    expect(client.post(BASE, json={**body, "booked_by": "second-booking"}), 409)
    print("Overlapping booking -> 409")
    print("PASS: simulated event relay -> FastAPI -> SQLite")


def main():
    with TemporaryDirectory(prefix="velxio-demo-") as work:
        settings = make_settings(
            Path(work),
            sensor_mode="ingest",
            ghost_demo_mode=True,
            demo_seed_bookings=False,
        )
        with TestClient(create_app(settings)) as client:
            run(client)


if __name__ == "__main__":
    main()
