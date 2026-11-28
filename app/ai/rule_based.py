"""Offline, deterministic assistant. Default for development, tests and as a
demo fallback when no API key or network is available.

Answers only from the given rooms: their statuses, capacity, room type and
listed inventory. Rooms without sensor data are never recommended or called free.
"""

from app.ai.base import Assistant
from app.ai.room_facts import (
    Requirements,
    describe_requirements,
    fit_note,
    known_features,
    meets,
    mentioned_rooms,
    mentions_unknown_room,
    parse_requirements,
    room_features,
)
from app.models.schemas import (
    AskResponse,
    BookingStatus,
    DataSource,
    Occupancy,
    Recommendation,
    RoomStatus,
)

GHOST_KEYWORDS = (
    "ghost",
    "booked but",
    "empty booking",
    "no-show",
    "nobody",
    "reserved",
    "not in use",
)
IN_USE_KEYWORDS = ("in use", "occupied", "busy")

# Same wording as the room cards.
STATUS_WORDS = {
    Occupancy.FREE: "free",
    Occupancy.OCCUPIED: "in use",
    Occupancy.GHOST_BOOKING: "reserved but not in use",
    Occupancy.UNKNOWN: "unavailable (no sensor data)",
}


def _released(rooms: list[RoomStatus], req: Requirements) -> list[RoomStatus]:
    """Rooms whose current booking the room board released because nobody came.
    A room someone has walked into since then is no longer offered."""
    return [
        r
        for r in rooms
        if r.ghost_released_at is not None
        and r.occupancy is not Occupancy.OCCUPIED
        and meets(r.room, req)
    ]


def _release_notice(released: list[RoomStatus]) -> str:
    if not released:
        return ""
    names = ", ".join(r.room.name for r in released)
    one = len(released) == 1
    return (
        f"{names} {'was' if one else 'were'} just released: nobody showed up for the "
        f"booking, so the room board gave {'it' if one else 'them'} back. "
        f"Want to book {'it' if one else 'one'}? "
    )


RELEASED_NOTE = "Just released: nobody showed up for the booking. Can be booked."


def _recommend(status: RoomStatus, note: str, requirements: Requirements) -> Recommendation:
    if not requirements.is_empty:
        note = f"{note} {fit_note(status.room, requirements)}"
    return Recommendation(
        room_id=status.room.id, room_name=status.room.name, occupancy=status.occupancy, note=note
    )


def _sample_count(status: RoomStatus) -> str:
    if status.occupancy_count is None:
        return ""
    return f" ({status.occupancy_count} people, sample count)"


def _describe_room(status: RoomStatus, req: Requirements) -> str:
    room = status.room
    kind = f"{room.room_type.lower()}, " if room.room_type else ""
    if status.occupancy is Occupancy.UNKNOWN:
        text = f"I have no sensor data for {room.name}, so I can't say whether it's free."
    elif status.occupancy is Occupancy.OCCUPIED:
        booked = status.booking_status is BookingStatus.BOOKED
        text = f"{room.name} ({kind}seats {room.capacity}) is in use{_sample_count(status)}."
        text += " It is booked right now." if booked else " It is not booked."
    else:
        text = f"{room.name} ({kind}seats {room.capacity}) is {STATUS_WORDS[status.occupancy]}."
    if req.min_capacity is not None:
        text += (
            f" It seats {room.capacity}, enough for {req.min_capacity}."
            if room.capacity >= req.min_capacity
            else f" It only seats {room.capacity}, not enough for {req.min_capacity}."
        )
    features = room_features(room)
    if req.features:
        for name in sorted(req.features):
            text += (
                f" Yes, {room.name} has {name} ({features[name]})."
                if name in features
                else f" No, {room.name} has no {name} listed."
            )
    elif room.inventory:
        items = ", ".join(f"{i.name} ({i.quantity})" for i in room.inventory)
        text += f" Equipment: {items}."
    else:
        text += " No equipment is listed."
    return text


class RuleBasedAssistant(Assistant):
    name = "rule_based"

    def answer(self, question: str, rooms: list[RoomStatus]) -> AskResponse:
        q = question.lower()
        all_rooms = [r.room for r in rooms]
        req = parse_requirements(question, all_rooms)
        sources = sorted({r.data_source for r in rooms if r.data_source})
        unknown = [r for r in rooms if r.occupancy is Occupancy.UNKNOWN]
        named_ids = {room.id for room in mentioned_rooms(question, all_rooms)}
        named = [r for r in rooms if r.room.id in named_ids]

        if named:
            answer = " ".join(_describe_room(r, req) for r in named)
            recs = [
                _recommend(r, f"{STATUS_WORDS[r.occupancy].capitalize()}.", req)
                for r in named
                if r.occupancy is not Occupancy.UNKNOWN
            ]
            released = _released(named, Requirements())
            return self._response(_release_notice(released) + answer, recs, sources)

        if mentions_unknown_room(question, all_rooms):
            known = ", ".join(r.room.name for r in rooms)
            answer = f"I don't know that room. I can only answer about: {known}."
            return self._response(answer, [], sources)

        fitting = [r for r in rooms if meets(r.room, req)]
        free = [r for r in fitting if r.occupancy is Occupancy.FREE]
        ghosts = [r for r in fitting if r.occupancy is Occupancy.GHOST_BOOKING]
        wanted = describe_requirements(req)

        asked_in_use = any(k in q for k in IN_USE_KEYWORDS) and "not in use" not in q
        if asked_in_use:
            in_use = [r for r in fitting if r.occupancy is Occupancy.OCCUPIED]
            if in_use:
                names = ", ".join(f"{r.room.name}{_sample_count(r)}" for r in in_use)
                answer = f"In use right now: {names}."
            else:
                answer = "No room is in use right now."
            recs = [_recommend(r, "In use.", req) for r in in_use]
        elif any(k in q for k in GHOST_KEYWORDS):
            if not ghosts:
                answer = (
                    "I don't see any ghost bookings right now."
                    if req.is_empty
                    else f"I don't see any reserved-but-unused {wanted} right now."
                )
            else:
                names = ", ".join(r.room.name for r in ghosts)
                answer = (
                    "These rooms are reserved but not in use (booked, but nobody is "
                    f"detected): {names}."
                )
            recs = [_recommend(r, "Reserved but not in use.", req) for r in ghosts]
        elif free:
            free.sort(key=lambda r: r.room.capacity)
            best = free[0]
            answer = f"{best.room.name} is free right now (capacity {best.room.capacity})."
            if req.features:
                features = room_features(best.room)
                has = ", ".join(f"{f} ({features[f]})" for f in sorted(req.features))
                answer += f" It has {has}."
            if ghosts:
                answer += (
                    f" {len(ghosts)} more room(s) are reserved but not in use - "
                    "check with the booking owner before using them."
                )
            recs = [_recommend(r, "Not booked and nobody detected.", req) for r in free]
            recs += [_recommend(r, "Reserved but not in use.", req) for r in ghosts]
        else:
            answer = f"I couldn't find a free {wanted} right now."
            if ghosts:
                answer += " Some reserved rooms are not in use - they may become available."
            recs = [_recommend(r, "Reserved but not in use.", req) for r in ghosts]

        released = [] if asked_in_use else _released(rooms, req)
        if released:
            answer = _release_notice(released) + answer
            listed = {rec.room_id for rec in recs}
            recs = [
                _recommend(r, RELEASED_NOTE, req) for r in released if r.room.id not in listed
            ] + recs

        missing = sorted(req.features - known_features(all_rooms))
        if missing:
            answer += f" No room lists {', '.join(missing)} in its equipment."
        if unknown:
            answer += f" No sensor data for {len(unknown)} room(s), so I can't judge those."
        return self._response(answer, recs, sources)

    def _response(
        self, answer: str, recs: list[Recommendation], sources: list[DataSource]
    ) -> AskResponse:
        return AskResponse(
            answer=answer, recommendations=recs, assistant=self.name, data_sources=sources
        )
