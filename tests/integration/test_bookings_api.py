"""Booking endpoints end to end. Demo data: HS-101 and LAB-103 are booked right now,
SR-102 is booked in 3 hours, SR-104 has no bookings."""

from datetime import UTC, datetime, timedelta


def slot(minutes_from_now: int, length_minutes: int = 60) -> tuple[str, str]:
    start = datetime.now(UTC) + timedelta(minutes=minutes_from_now)
    return start.isoformat(), (start + timedelta(minutes=length_minutes)).isoformat()


def booking_body(room_id: str = "SR-104", minutes_from_now: int = 0, **overrides) -> dict:
    start, end = slot(minutes_from_now)
    body = {"room_id": room_id, "booked_by": "lena", "start": start, "end": end}
    body.update(overrides)
    return body


def states(client) -> dict[str, str]:
    return {r["room_id"]: r["state"] for r in client.get("/api/v1/bookings/availability").json()}


def test_availability_reflects_demo_bookings(client):
    assert states(client) == {
        "HS-101": "taken",
        "LAB-103": "taken",
        "SR-102": "available",  # its booking starts in 3 h, outside the default 1-hour window
        "SR-104": "available",
    }


def test_book_then_room_is_taken_and_second_booking_conflicts(client):
    created = client.post("/api/v1/bookings", json=booking_body())

    assert created.status_code == 201
    assert created.json()["status"] == "active"
    assert states(client)["SR-104"] == "taken"

    clash = client.post("/api/v1/bookings", json=booking_body(minutes_from_now=30, booked_by="max"))
    assert clash.status_code == 409
    assert "already booked" in clash.json()["detail"]


def test_cancel_makes_room_available_again(client):
    booking_id = client.post("/api/v1/bookings", json=booking_body()).json()["id"]

    response = client.delete(f"/api/v1/bookings/{booking_id}")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert states(client)["SR-104"] == "available"
    assert client.delete(f"/api/v1/bookings/{booking_id}").status_code == 409


def test_booking_feeds_room_status(client):
    # SR-102 is free with nobody present; once booked with nobody there it's a ghost booking.
    booking_id = client.post("/api/v1/bookings", json=booking_body("SR-102")).json()["id"]
    assert client.get("/api/v1/rooms/SR-102").json()["occupancy"] == "ghost_booking"

    client.delete(f"/api/v1/bookings/{booking_id}")
    assert client.get("/api/v1/rooms/SR-102").json()["occupancy"] == "free"


def test_list_and_get_bookings(client):
    booking_id = client.post("/api/v1/bookings", json=booking_body(booked_by="max")).json()["id"]

    mine = client.get("/api/v1/bookings", params={"booked_by": "max"}).json()

    assert [b["id"] for b in mine] == [booking_id]
    assert client.get(f"/api/v1/bookings/{booking_id}").json()["booked_by"] == "max"
    assert client.get("/api/v1/bookings/999999").status_code == 404


def test_availability_can_filter_by_state(client):
    response = client.get("/api/v1/bookings/availability", params={"state": "taken"})

    assert [r["room_id"] for r in response.json()] == ["HS-101", "LAB-103"]


def post_status(client, body: dict) -> int:
    return client.post("/api/v1/bookings", json=body).status_code


def test_invalid_requests_are_rejected(client):
    start, end = slot(0)
    assert post_status(client, booking_body("NOPE")) == 404
    # end before start
    assert post_status(client, booking_body(start=end, end=start)) == 422
    # no timezone offset: ambiguous, so rejected
    naive = booking_body(start="2026-11-27T10:00", end="2026-11-27T11:00")
    assert post_status(client, naive) == 422
    # entirely in the past
    assert post_status(client, booking_body(minutes_from_now=-180)) == 422
    # missing user
    body = booking_body()
    del body["booked_by"]
    assert post_status(client, body) == 422
