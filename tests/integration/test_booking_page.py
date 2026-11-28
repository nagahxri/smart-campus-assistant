"""The main page's booking dialog: the HTML is served, and the exact requests app.js
sends (UTC "Z" times, optional title, room/day lookup) work against the API."""

from datetime import UTC, datetime, timedelta


def as_js_iso(moment: datetime) -> str:
    """What app.js sends via Date.toISOString(): UTC, milliseconds, trailing "Z"."""
    return moment.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def ui_slot(hours_from_now: int = 2) -> tuple[str, str]:
    start = (datetime.now(UTC) + timedelta(hours=hours_from_now)).replace(second=0, microsecond=0)
    return as_js_iso(start), as_js_iso(start + timedelta(hours=1))


def test_main_page_has_booking_dialog(client):
    response = client.get("/")

    assert response.status_code == 200
    for element_id in ("booking-dialog", "booking-date", "booking-start", "booking-end"):
        assert f'id="{element_id}"' in response.text


def test_booking_script_is_served(client):
    response = client.get("/static/js/app.js")

    assert response.status_code == 200
    assert "openBooking" in response.text


def test_booking_as_sent_by_ui_is_saved_and_listed_for_room(client):
    start, end = ui_slot()
    body = {"room_id": "SR-104", "booked_by": "lena", "start": start, "end": end}

    created = client.post("/api/v1/bookings", json=body)

    assert created.status_code == 201
    assert created.json()["title"] == "Room booking"  # UI omits an empty purpose
    listed = client.get("/api/v1/bookings", params={"room_id": "SR-104", "status": "active"})
    assert [b["id"] for b in listed.json()] == [created.json()["id"]]


def test_ui_booking_into_taken_slot_gets_readable_409(client):
    start, end = ui_slot()
    body = {"room_id": "SR-104", "booked_by": "lena", "start": start, "end": end}
    client.post("/api/v1/bookings", json=body)

    clash = client.post("/api/v1/bookings", json={**body, "booked_by": "max"})

    assert clash.status_code == 409
    assert isinstance(clash.json()["detail"], str)  # app.js shows it as-is


def test_booking_times_accept_any_minute_and_errors_are_shown_by_app_js(client):
    # step="900" made e.g. 16:10 invalid, and the browser silently refused to submit.
    html = client.get("/").text

    assert 'step="900"' not in html
    assert 'id="booking-form" method="dialog" novalidate' in html


def test_static_assets_are_cache_busted(client):
    html = client.get("/").text

    assert "/static/js/app.js?v=" in html
    assert "/static/css/style.css?v=" in html
