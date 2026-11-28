"""What we send to an external AI provider, and how we check its reply.

Only allowlisted room fields leave the app. Booking titles and status reasons
(which may quote the title) can contain people's names, so they are never sent.
"""

import json
import re

from app.ai.room_facts import Requirements, features_in_text, room_features
from app.models.schemas import Recommendation, Room, RoomStatus

SYSTEM_PROMPT = (
    "You are a campus room assistant for students and staff. Rewrite the draft answer in "
    "1-3 short, friendly sentences, in the language of the question, using ONLY the JSON "
    "data provided. Never name or invent rooms that are not in the data. The "
    "recommendations are already decided: mention only rooms listed in 'recommendations' "
    "or 'asked_about', lead with the first recommendation, and never suggest, name or rank "
    "any other room. If both lists are empty, do not name any room. Never change a room's "
    "status and use the room-card wording: free, in use, reserved but not in use (booked "
    "but nobody detected), unavailable (no sensor data - never call these free). Mention "
    "equipment only if it is listed in that room's 'inventory'; if it is not listed, the "
    "room does not have it. People counts are sample data - say so if you mention them. "
    "If any data_source is 'simulated', do not describe the readings as real sensor data."
)

ROOM_STATUS_WORDS = {
    "free": "free",
    "in_use": "in use",
    "reserved_not_in_use": "reserved but not in use",
    "unavailable": "unavailable (no sensor data)",
}


def _room_entry(status: RoomStatus) -> dict:
    booking = status.current_booking
    entry = {
        "room_id": status.room.id,
        "name": status.room.name,
        "room_type": status.room.room_type,
        "building": status.room.building,
        "floor": status.room.floor,
        "capacity": status.room.capacity,
        "inventory": [{"name": i.name, "quantity": i.quantity} for i in status.room.inventory],
        "occupancy": status.occupancy.value,
        "room_status": ROOM_STATUS_WORDS.get(status.room_status.value)
        if status.room_status
        else None,
        "booking_status": status.booking_status.value if status.booking_status else None,
        "booking_start": booking.start.isoformat() if booking else None,
        "booking_end": booking.end.isoformat() if booking else None,
        "data_source": status.data_source.value if status.data_source else None,
    }
    if status.occupancy_count is not None:
        entry["occupancy_count"] = status.occupancy_count
        entry["occupancy_count_is_sample"] = True
        entry["measured_at"] = status.measured_at.isoformat() if status.measured_at else None
    return entry


def build_context(
    rooms: list[RoomStatus],
    recommendations: list[Recommendation],
    requirements: Requirements | None = None,
    asked_about: list[Room] | None = None,
) -> dict:
    """Privacy-safe payload: no booking titles, reasons, notes or device ids."""
    context: dict = {
        "rooms": [_room_entry(r) for r in rooms],
        "recommendations": [
            {"room_id": r.room_id, "room_name": r.room_name, "occupancy": r.occupancy.value}
            for r in recommendations
        ],
        "asked_about": [{"room_id": r.id, "room_name": r.name} for r in asked_about or []],
    }
    if requirements is not None and not requirements.is_empty:
        context["requirements"] = {
            "min_capacity": requirements.min_capacity,
            "features": sorted(requirements.features),
            "room_types": sorted(requirements.room_types),
        }
    return context


def build_user_message(question: str, context: dict, draft: str) -> str:
    return f"Data:\n{json.dumps(context)}\n\nDraft answer:\n{draft}\n\nQuestion: {question}"


def _names(text: str, status: RoomStatus) -> bool:
    lowered = text.lower()
    return any(
        re.search(rf"(?<!\w){re.escape(term.lower())}(?!\w)", lowered)
        for term in (status.room.name, status.room.id)
    )


def mentions_only_recommended(
    text: str, rooms: list[RoomStatus], recommended_ids: list[str]
) -> bool:
    """False if the text names a room that is not recommended, or skips the top pick."""
    allowed = set(recommended_ids)
    if any(_names(text, r) for r in rooms if r.room.id not in allowed):
        return False
    if recommended_ids:
        top = next((r for r in rooms if r.room.id == recommended_ids[0]), None)
        if top is not None and not _names(text, top):
            return False
    return True


def mentions_only_listed_features(
    text: str, recommended_rooms: list[Room], requirements: Requirements
) -> bool:
    """False if the text names equipment that no recommended room lists and nobody asked for."""
    allowed = set(requirements.features)
    for room in recommended_rooms:
        allowed |= set(room_features(room))
    return features_in_text(text) <= allowed
