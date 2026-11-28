"""What we send to an LLM, and how we check its reply.

Only allowlisted room fields leave the rule-based layer. Booking titles and
status reasons (which may quote the title) can contain people's names, so they
are never sent. The model only sees the rooms it is allowed to mention; other
rooms are summarised as counts so it is not tempted to name them.
"""

import json
import re
from collections import Counter

from app.ai.room_facts import Requirements, features_in_text, room_features
from app.models.schemas import AskResponse, Recommendation, Room, RoomStatus

SYSTEM_PROMPT = """\
You are a friendly campus room assistant for students and staff.
You get a question, a DRAFT answer that is already correct, and room data.
Rewrite the draft as a short, natural reply (1-3 sentences) in the language of the question.

Hard rules. A reply that breaks any of them is thrown away:
1. Mention only rooms from ALLOWED ROOMS. Write each room name exactly as given,
   e.g. "Study Room 1" - never "room 1", "the study room" or a translated name.
2. If ALLOWED ROOMS is not "none", the first room in it must appear in your reply.
3. Never name any other room, not even to say it is busy. Other rooms may only be
   mentioned as a number, the way the draft does.
4. Mention equipment only from ALLOWED EQUIPMENT. Do not mention any other equipment
   or facilities (computers, screens, sockets, charging, network, microphones, ...)
   unless it is in that list. Do not suggest bringing or using equipment.
5. Keep every fact from the draft (statuses, capacities, quantities) and add no new
   facts, times, directions or advice.
6. Status wording: free, in use, reserved but not in use, unavailable (no sensor data).
   Never call an unavailable room free.
7. People counts are sample data - say so if you mention one. If data_source is
   "simulated" or "simulated_board", do not describe readings as real sensor data.
8. If the draft says a room was just released because nobody showed up, keep that
   and the offer to book it.
9. Output only the reply text: no greeting line, no lists, no markdown, no notes.

Example
ALLOWED ROOMS: Study Room 1, Study Room 2
ALLOWED EQUIPMENT: Desks, Power sockets, Whiteboard, Projector
Draft: Study Room 1 is free right now (capacity 14). 1 more room(s) are reserved but not \
in use - check with the booking owner before using them.
Reply: Study Room 1 is free right now and seats up to 14 people. One more room is reserved \
but not in use, so check with the booking owner before using it."""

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
        "just_released_no_show": status.ghost_released_at is not None,
    }
    if status.occupancy_count is not None:
        entry["occupancy_count"] = status.occupancy_count
        entry["occupancy_count_is_sample"] = True
        entry["measured_at"] = status.measured_at.isoformat() if status.measured_at else None
    return entry


def _names(text: str, status: RoomStatus) -> bool:
    lowered = text.lower()
    return any(
        re.search(rf"(?<!\w){re.escape(term.lower())}(?!\w)", lowered)
        for term in (status.room.name, status.room.id)
    )


def allowed_room_ids(
    base: AskResponse, asked_about: list[Room], rooms: list[RoomStatus]
) -> list[str]:
    """Rooms the model may name, top recommendation first: recommendations, rooms the
    user asked about, and rooms the (trusted) rule-based draft already names."""
    ids = [r.room_id for r in base.recommendations]
    ids += [room.id for room in asked_about]
    ids += [r.room.id for r in rooms if _names(base.answer, r)]
    return list(dict.fromkeys(ids))


def allowed_equipment(allowed_rooms: list[Room], requirements: Requirements) -> list[str]:
    """Inventory names of the allowed rooms, plus equipment the user asked about."""
    names = [item.name for room in allowed_rooms for item in room.inventory]
    covered = {f for room in allowed_rooms for f in room_features(room)}
    names += sorted(requirements.features - covered)
    return list(dict.fromkeys(names))


def build_context(
    rooms: list[RoomStatus],
    recommendations: list[Recommendation],
    requirements: Requirements | None = None,
    allowed_ids: list[str] | None = None,
) -> dict:
    """Privacy-safe payload: no booking titles, reasons, notes or device ids.

    Full details only for allowed rooms; the rest is reduced to status counts.
    """
    allowed = set(allowed_ids if allowed_ids is not None else (r.room.id for r in rooms))
    others = Counter(
        ROOM_STATUS_WORDS.get(r.room_status.value, r.room_status.value)
        if r.room_status
        else r.occupancy.value
        for r in rooms
        if r.room.id not in allowed
    )
    context: dict = {
        "rooms": [_room_entry(r) for r in rooms if r.room.id in allowed],
        "other_rooms_by_status": dict(sorted(others.items())),
        "recommendations": [
            {"room_id": r.room_id, "room_name": r.room_name, "occupancy": r.occupancy.value}
            for r in recommendations
        ],
    }
    if requirements is not None and not requirements.is_empty:
        context["requirements"] = {
            "min_capacity": requirements.min_capacity,
            "features": sorted(requirements.features),
            "room_types": sorted(requirements.room_types),
        }
    return context


def build_user_message(
    question: str,
    context: dict,
    draft: str,
    allowed_rooms: list[Room] | None = None,
    equipment: list[str] | None = None,
) -> str:
    room_list = ", ".join(room.name for room in allowed_rooms or []) or "none"
    equipment_list = ", ".join(equipment or []) or "none"
    return (
        f"ALLOWED ROOMS: {room_list}\n"
        f"ALLOWED EQUIPMENT: {equipment_list}\n\n"
        f"Room data (JSON):\n{json.dumps(context)}\n\n"
        f"Draft: {draft}\n\n"
        f"Question: {question}\n\n"
        "Reply:"
    )


def mentions_only_recommended(
    text: str, rooms: list[RoomStatus], recommended_ids: list[str]
) -> bool:
    """False if the text names a room that is not allowed, or skips the first one."""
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
    """False if the text names equipment that no allowed room lists and nobody asked for."""
    allowed = set(requirements.features)
    for room in recommended_rooms:
        allowed |= set(room_features(room))
    return features_in_text(text) <= allowed
