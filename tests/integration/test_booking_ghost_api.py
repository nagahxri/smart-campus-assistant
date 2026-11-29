"""A device no-show event flags a booking without releasing its slot."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.models.schemas import BookingGhostIn
from app.services.bookings import (
    BookingGhostConflictError,
    BookingNotFoundError,
    BookingService,
)
from app.services.repository import RoomRepository
from tests.conftest import TEST_INGEST_TOKEN, make_settings

BOOKINGS = "/api/v1/bookings"
INGEST_HEADERS = {"X-Ingest-Token": TEST_INGEST_TOKEN}


def create_booking(client, *, starts_in_minutes: int = -35) -> dict:
    start = datetime.now(UTC) + timedelta(minutes=starts_in_minutes)
    response = client.post(
        BOOKINGS,
        json={
            "room_id": "STUR01",
            "booked_by": "ghost-test",
            "start": start.isoformat(),
            "end": (start + timedelta(minutes=60)).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def event_payload(booking: dict, **overrides: object) -> dict:
    return {
        "event_id": str(uuid4()),
        "room_id": booking["room_id"],
        "device_id": "xiao-velxio-test",
        "empty_seconds": 1800,
        "source": "simulated",
        **overrides,
    }


def ghost_url(booking: dict) -> str:
    return f"{BOOKINGS}/{booking['id']}/ghost"


def test_ghost_event_is_persisted_without_releasing_slot(ingest_client):
    booking = create_booking(ingest_client)
    payload = event_payload(booking)

    first = ingest_client.post(
        ghost_url(booking), json=payload, headers=INGEST_HEADERS
    )
    assert first.status_code == 201, first.text
    event = first.json()
    assert event["booking_id"] == booking["id"]
    assert event["event_id"] == payload["event_id"]
    assert event["source"] == "simulated"

    repeat = ingest_client.post(
        ghost_url(booking), json=payload, headers=INGEST_HEADERS
    )
    assert repeat.status_code == 200, repeat.text
    assert repeat.json() == event

    changed = ingest_client.post(
        ghost_url(booking),
        json={**payload, "empty_seconds": 1801},
        headers=INGEST_HEADERS,
    )
    assert changed.status_code == 409, changed.text

    stored = ingest_client.get(f"{BOOKINGS}/{booking['id']}")
    assert stored.status_code == 200, stored.text
    assert stored.json()["status"] == "active"
    assert stored.json()["no_show_event"] == event

    clash = ingest_client.post(
        BOOKINGS,
        json={
            "room_id": booking["room_id"],
            "booked_by": "another-user",
            "start": booking["start"],
            "end": booking["end"],
        },
    )
    assert clash.status_code == 409, clash.text


def test_exact_retry_is_acknowledged_after_cancellation(ingest_client):
    booking = create_booking(ingest_client)
    payload = event_payload(booking)

    first = ingest_client.post(
        ghost_url(booking), json=payload, headers=INGEST_HEADERS
    )
    assert first.status_code == 201, first.text
    cancelled = ingest_client.delete(f"{BOOKINGS}/{booking['id']}")
    assert cancelled.status_code == 200, cancelled.text

    repeat = ingest_client.post(
        ghost_url(booking), json=payload, headers=INGEST_HEADERS
    )
    assert repeat.status_code == 200, repeat.text
    assert repeat.json() == first.json()

    new_event = ingest_client.post(
        ghost_url(booking), json=event_payload(booking), headers=INGEST_HEADERS
    )
    assert new_event.status_code == 409, new_event.text


def test_new_event_rejects_wrong_room_and_future_booking(ingest_client):
    current = create_booking(ingest_client)
    wrong_room = ingest_client.post(
        ghost_url(current),
        json=event_payload(current, room_id="STUR02"),
        headers=INGEST_HEADERS,
    )
    assert wrong_room.status_code == 409, wrong_room.text

    future = create_booking(ingest_client, starts_in_minutes=90)
    early = ingest_client.post(
        ghost_url(future), json=event_payload(future), headers=INGEST_HEADERS
    )
    assert early.status_code == 409, early.text


def test_ghost_event_requires_ingest_token(ingest_client):
    booking = create_booking(ingest_client)
    payload = event_payload(booking)

    for headers in ({}, {"X-Ingest-Token": "wrong"}):
        response = ingest_client.post(
            ghost_url(booking), json=payload, headers=headers
        )
        assert response.status_code == 401, response.text


def test_second_event_id_cannot_replace_first_no_show(ingest_client):
    booking = create_booking(ingest_client)
    first = ingest_client.post(
        ghost_url(booking), json=event_payload(booking), headers=INGEST_HEADERS
    )
    assert first.status_code == 201, first.text

    second = ingest_client.post(
        ghost_url(booking), json=event_payload(booking), headers=INGEST_HEADERS
    )
    assert second.status_code == 409, second.text

    stored = ingest_client.get(f"{BOOKINGS}/{booking['id']}")
    assert stored.status_code == 200, stored.text
    assert stored.json()["status"] == "active"
    assert stored.json()["no_show_event"] == first.json()


def test_new_event_at_booking_end_is_rejected_but_retry_is_acknowledged(
    client, settings
):
    booking = create_booking(client)
    service = BookingService(settings.database_path)
    end = datetime.fromisoformat(booking["end"])
    payload = BookingGhostIn.model_validate(event_payload(booking))

    # Окончание интервала не входит в бронь.
    with pytest.raises(BookingGhostConflictError, match="not currently active"):
        service.record_ghost_event(booking["id"], payload, now=end)
    assert service.get_booking(booking["id"]).no_show_event is None

    saved, created = service.record_ghost_event(
        booking["id"], payload, now=end - timedelta(microseconds=1)
    )
    assert created is True

    replay, created = service.record_ghost_event(booking["id"], payload, now=end)
    assert created is False
    assert replay == saved


def test_demo_refresh_removes_only_demo_booking_events(client, settings):
    regular = create_booking(client)
    service = BookingService(settings.database_path)
    repository = RoomRepository(settings.database_path)

    # In this fixture, only seeded demo bookings have no booked_by value.
    demo = next(booking for booking in service.list_bookings() if booking.booked_by is None)

    demo_payload = BookingGhostIn.model_validate(
        event_payload({"room_id": demo.room_id}, empty_seconds=30)
    )
    demo_event, demo_created = service.record_ghost_event(
        demo.id, demo_payload, now=demo.start + timedelta(seconds=30), demo_mode=True
    )
    assert demo_created is True
    assert service.get_booking(demo.id).no_show_event == demo_event

    regular_payload = BookingGhostIn.model_validate(event_payload(regular))
    regular_event, regular_created = service.record_ghost_event(
        regular["id"], regular_payload
    )
    assert regular_created is True

    repository.seed_demo_data(refresh_bookings=True)

    # The old demo booking and its no-show event must both be removed.
    replacement = next(
        booking
        for booking in service.list_bookings(room_id=demo.room_id)
        if booking.booked_by is None
    )
    assert replacement.id != demo.id
    assert service.get_booking(replacement.id).no_show_event is None

    # A stale event would be acknowledged instead of raising BookingNotFoundError.
    with pytest.raises(BookingNotFoundError):
        service.record_ghost_event(demo.id, demo_payload)

    retained = service.get_booking(regular["id"])
    assert retained.status == "active"
    assert retained.no_show_event == regular_event


@pytest.mark.parametrize(
    ("demo_mode", "source", "minimum"),
    [
        (False, "simulated", 1800),
        (False, "hardware", 1800),
        (True, "simulated", 30),
        (True, "hardware", 1800),
    ],
)
def test_ghost_duration_policy(client, settings, demo_mode, source, minimum):
    booking = create_booking(client)
    service = BookingService(settings.database_path)

    short = BookingGhostIn.model_validate(
        event_payload(booking, source=source, empty_seconds=minimum - 1)
    )
    with pytest.raises(BookingGhostConflictError, match=f"at least {minimum}"):
        service.record_ghost_event(booking["id"], short, demo_mode=demo_mode)
    assert service.get_booking(booking["id"]).no_show_event is None

    exact = BookingGhostIn.model_validate(
        event_payload(booking, source=source, empty_seconds=minimum)
    )
    saved, created = service.record_ghost_event(booking["id"], exact, demo_mode=demo_mode)
    assert created is True
    assert saved.empty_seconds == minimum

    replay, created = service.record_ghost_event(booking["id"], exact, demo_mode=False)
    assert created is False
    assert replay == saved


@pytest.mark.parametrize(("demo_mode", "expected_status"), [(False, 409), (True, 201)])
def test_ghost_demo_mode_reaches_http_route(tmp_path, demo_mode, expected_status):
    settings = make_settings(tmp_path, sensor_mode="ingest", ghost_demo_mode=demo_mode)

    with TestClient(create_app(settings)) as client:
        booking = create_booking(client)
        payload = event_payload(booking, source="simulated", empty_seconds=30)

        response = client.post(ghost_url(booking), json=payload, headers=INGEST_HEADERS)
        assert response.status_code == expected_status, response.text

        stored = client.get(f"{BOOKINGS}/{booking['id']}")
        assert stored.status_code == 200, stored.text
        assert stored.json()["status"] == "active"

        if demo_mode:
            event = response.json()
            assert event["source"] == "simulated"
            assert event["empty_seconds"] == 30
            assert stored.json()["no_show_event"] == event
        else:
            assert "at least 1800" in response.json()["detail"]
            assert stored.json()["no_show_event"] is None
