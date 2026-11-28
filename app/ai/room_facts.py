"""Room equipment, room types and question requirements, shared by all assistants.

Everything here is derived from the actual room data: `Room.inventory` is the
source of truth for equipment (an item that is not listed is not there) and
`Room.room_type` for the kind of room. Assistants must not claim anything else.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from app.models.schemas import Room


@dataclass(frozen=True)
class Feature:
    question_terms: tuple[str, ...]  # words a user may use when asking
    inventory_terms: tuple[str, ...]  # words that appear in inventory item names


FEATURES: dict[str, Feature] = {
    "projector": Feature(("projector", "beamer"), ("projector",)),
    "whiteboard": Feature(("whiteboard",), ("whiteboard",)),
    "computers": Feature(("computer", "pc", "desktop"), ("pc", "computer")),
    "microphone": Feature(("microphone", "mic", "sound system"), ("microphone", "sound system")),
    "power sockets": Feature(
        ("power socket", "socket", "outlet", "plug", "charging", "steckdose"),
        ("power socket", "socket"),
    ),
    "hdmi": Feature(("hdmi", "usb-c"), ("hdmi", "usb-c")),
    "ethernet": Feature(("ethernet", "lan", "network"), ("ethernet", "network")),
    "monitors": Feature(("monitor",), ("monitor",)),
    "desks": Feature(("desk",), ("desk",)),
}

# A single word that selects every room type containing it ("lab" -> "computer lab").
ROOM_TYPE_WORDS = ("lab", "hall", "seminar")

_PEOPLE = (
    r"(?:people|persons|students|seats|participants|of\s+us|"
    r"personen|leute|studenten|studierende|plätze)"
)
CAPACITY_PATTERNS = (
    re.compile(rf"\b(\d{{1,4}})\s*\+?\s*{_PEOPLE}\b"),
    re.compile(r"\bgroup\s+of\s+(\d{1,4})\b"),
    re.compile(r"\bcapacity\s*(?:of\s*)?(\d{1,4})\b"),
)
# "Room 999", "Hall 7", "Lab 2b": a reference to a specific room by number.
ROOM_REFERENCE = re.compile(r"(?<!\w)(?:room|hall|lab|raum)\s+[a-z]?\d+[a-z]?(?!\w)")


@dataclass(frozen=True)
class Requirements:
    min_capacity: int | None = None
    features: frozenset[str] = field(default_factory=frozenset)
    room_types: frozenset[str] = field(default_factory=frozenset)  # lower-case room_type values

    @property
    def is_empty(self) -> bool:
        return self.min_capacity is None and not self.features and not self.room_types


def _contains(text: str, term: str, plural: bool = True) -> bool:
    suffix = r"(?:s|es|n)?" if plural else ""
    pattern = rf"(?<!\w){re.escape(term.lower())}{suffix}(?!\w)"
    return re.search(pattern, text.lower()) is not None


def feature_for_item(item_name: str) -> str:
    """Canonical feature for an inventory item; unmapped items keep their own name."""
    for name, feature in FEATURES.items():
        if any(_contains(item_name, term) for term in feature.inventory_terms):
            return name
    return item_name.strip().lower()


def room_features(room: Room) -> dict[str, str]:
    """Feature -> quantity, from the room's inventory."""
    features: dict[str, str] = {}
    for item in room.inventory:
        name = feature_for_item(item.name)
        features[name] = (
            f"{features[name]} + {item.quantity}" if name in features else item.quantity
        )
    return features


def has_feature(room: Room, name: str) -> bool:
    return name in room_features(room)


def known_features(rooms: Iterable[Room]) -> set[str]:
    return {name for room in rooms for name in room_features(room)}


def features_in_text(text: str, extra: Iterable[str] = ()) -> set[str]:
    """Features a text talks about: mapped aliases plus exact unmapped feature names."""
    found = {
        name
        for name, feature in FEATURES.items()
        if any(_contains(text, term) for term in feature.question_terms)
    }
    found |= {name for name in extra if name not in FEATURES and _contains(text, name)}
    return found


def known_room_types(rooms: Iterable[Room]) -> set[str]:
    return {room.room_type.lower() for room in rooms if room.room_type}


def _room_types_in(question: str, room_types: set[str]) -> set[str]:
    found = {t for t in room_types if _contains(question, t)}
    for word in ROOM_TYPE_WORDS:
        if _contains(question, word):
            found |= {t for t in room_types if word in t.split()}
    return found


def parse_requirements(question: str, rooms: Iterable[Room] = ()) -> Requirements:
    """Extract capacity, equipment and room-type requirements from a question."""
    rooms = list(rooms)
    q = question.lower()
    capacities = [int(m) for p in CAPACITY_PATTERNS for m in p.findall(q)]
    return Requirements(
        min_capacity=max(capacities) if capacities else None,
        features=frozenset(features_in_text(q, known_features(rooms))),
        room_types=frozenset(_room_types_in(q, known_room_types(rooms))),
    )


def meets(room: Room, requirements: Requirements) -> bool:
    if requirements.min_capacity is not None and room.capacity < requirements.min_capacity:
        return False
    if requirements.room_types and (room.room_type or "").lower() not in requirements.room_types:
        return False
    return all(has_feature(room, f) for f in requirements.features)


def _named_exactly(question: str, room: Room) -> bool:
    return _contains(question, room.name, plural=False) or _contains(
        question, room.id, plural=False
    )


def _short_references(question: str, rooms: list[Room]) -> list[str]:
    """References like 'room 1' that are not part of a full room name in the question."""
    text = question.lower()
    for room in rooms:
        for term in (room.name, room.id):
            text = re.sub(rf"(?<!\w){re.escape(term.lower())}(?!\w)", " ", text)
    return ROOM_REFERENCE.findall(text)


def mentioned_rooms(question: str, rooms: Iterable[Room]) -> list[Room]:
    """Rooms named in the question by full name, id, or a short reference like 'room 1'."""
    rooms = list(rooms)
    references = _short_references(question, rooms)
    return [
        room
        for room in rooms
        if _named_exactly(question, room)
        or any(_contains(room.name, ref, plural=False) for ref in references)
    ]


def mentions_unknown_room(question: str, rooms: Iterable[Room]) -> bool:
    """True if the question refers to a numbered room that does not exist."""
    rooms = list(rooms)
    return any(
        not any(_contains(room.name, ref, plural=False) for room in rooms)
        for ref in _short_references(question, rooms)
    )


def describe_requirements(requirements: Requirements) -> str:
    """E.g. 'study room with projector for 10+ people' (always contains a noun)."""
    text = " or ".join(sorted(requirements.room_types)) or "room"
    if requirements.features:
        text += " with " + " and ".join(sorted(requirements.features))
    if requirements.min_capacity is not None:
        text += f" for {requirements.min_capacity}+ people"
    return text


def fit_note(room: Room, requirements: Requirements) -> str:
    """Why a room fits, e.g. 'Seats 8, has projector (1).'"""
    features = room_features(room)
    parts = [f"Seats {room.capacity}"]
    parts += [f"has {f} ({features[f]})" for f in sorted(requirements.features) if f in features]
    return ", ".join(parts) + "."
