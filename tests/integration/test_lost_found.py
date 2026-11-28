from datetime import datetime, timedelta


def test_pages_link_to_each_other(client):
    rooms = client.get("/")
    lost = client.get("/lost-found")

    assert rooms.status_code == 200
    assert 'href="/lost-found"' in rooms.text
    assert lost.status_code == 200
    assert "belongings that may have been left behind" in lost.text
    assert 'href="/"' in lost.text
    assert "Ask the assistant" in rooms.text
    assert "Ask the assistant" not in lost.text


def test_sample_reports_keep_notification_and_collection_separate(client):
    response = client.get("/api/v1/lost-found")

    assert response.status_code == 200
    reports = response.json()
    assert len(reports) == 5
    assert [report["detected_at"] for report in reports] == sorted(
        (report["detected_at"] for report in reports), reverse=True
    )
    known_rooms = {"LECH31", "SEMR01", "STUR01", "STUR02", "CLAB01"}
    assert {report["room_id"] for report in reports} <= known_rooms

    study = next(report for report in reports if report["id"] == "lf-stur01")
    assert study["room_name"] == "Study Room 1"
    assert study["staff_notification_status"] == "sent"
    assert study["item_collection_status"] == "not_collected"
    assert study["description"] == "A possible unattended object was noticed in this room."
    detected = datetime.fromisoformat(study["detected_at"])
    ended = datetime.fromisoformat(study["related_booking_end"])
    assert detected - ended == timedelta(minutes=8)

    lab = next(report for report in reports if report["id"] == "lf-clab01")
    assert lab["staff_notification_status"] == "failed"
    assert lab["related_booking_end"] is None
    assert lab["item_collection_status"] == "not_collected"

    collected = [report for report in reports if report["item_collection_status"] == "collected"]
    assert collected
    assert all(report["collected_at"] and report["collection_location"] for report in collected)
    assert all("laptop" not in report["description"].lower() for report in reports)
    assert all("booking_source" not in report for report in reports)
