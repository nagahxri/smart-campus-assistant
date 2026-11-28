"""Sample Lost & Found reports.

These are illustrative records for the prototype. They are not live camera
detections and they do not identify an object. A later integration can replace
`list_sample_reports` without changing the page.
"""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.models.schemas import ItemCollectionStatus, LostItemReport, StaffNotificationStatus
from app.services.room_catalog import CATALOG

VIENNA = ZoneInfo("Europe/Vienna")
DESCRIPTION = "A possible unattended object was noticed in this room."
LOST_AND_FOUND_DESK = "Campus Lost & Found desk, Main building"


def _local(days_ago: int, hour: int, minute: int) -> datetime:
    """A Vienna wall-clock time, stored as UTC. Rolls back a day if it is still in the future."""
    now_local = datetime.now(VIENNA)
    local = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    local = local - timedelta(days=days_ago)
    if local > now_local:
        local = local - timedelta(days=1)
    return local.astimezone(UTC)


def _report(
    report_id: str,
    room_id: str,
    detected_at: datetime,
    staff: StaffNotificationStatus,
    collected: ItemCollectionStatus,
    *,
    collected_at: datetime | None = None,
    collection_location: str | None = None,
    related_booking_end: datetime | None = None,
) -> LostItemReport:
    room = CATALOG[room_id]
    return LostItemReport(
        id=report_id,
        room_id=room.id,
        room_name=room.name,
        detected_at=detected_at,
        description=DESCRIPTION,
        staff_notification_status=staff,
        item_collection_status=collected,
        collected_at=collected_at,
        collection_location=collection_location,
        related_booking_end=related_booking_end,
    )


def list_sample_reports() -> list[LostItemReport]:
    """Newest sample report first. Notification status does not imply collection."""
    study_room = _local(0, 11, 8)
    seminar = _local(1, 18, 22)
    lab = _local(0, 9, 15)
    lecture = _local(2, 14, 40)
    study_two = _local(0, 8, 5)
    reports = [
        _report(
            "lf-stur01",
            "STUR01",
            study_room,
            StaffNotificationStatus.SENT,
            ItemCollectionStatus.NOT_COLLECTED,
            related_booking_end=study_room - timedelta(minutes=8),
        ),
        _report(
            "lf-semr01",
            "SEMR01",
            seminar,
            StaffNotificationStatus.SENT,
            ItemCollectionStatus.COLLECTED,
            collected_at=seminar + timedelta(minutes=43),
            collection_location=LOST_AND_FOUND_DESK,
        ),
        _report(
            "lf-clab01",
            "CLAB01",
            lab,
            StaffNotificationStatus.FAILED,
            ItemCollectionStatus.NOT_COLLECTED,
        ),
        _report(
            "lf-lech31",
            "LECH31",
            lecture,
            StaffNotificationStatus.NOT_SENT,
            ItemCollectionStatus.NOT_COLLECTED,
        ),
        _report(
            "lf-stur02",
            "STUR02",
            study_two,
            StaffNotificationStatus.SENT,
            ItemCollectionStatus.COLLECTED,
            collected_at=study_two + timedelta(minutes=35),
            collection_location=LOST_AND_FOUND_DESK,
        ),
    ]
    return sorted(reports, key=lambda report: report.detected_at, reverse=True)
