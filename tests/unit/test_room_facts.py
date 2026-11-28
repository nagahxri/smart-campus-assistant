import pytest

from app.ai.room_facts import (
    feature_for_item,
    has_feature,
    mentioned_rooms,
    mentions_unknown_room,
    parse_requirements,
    room_features,
)
from app.models.schemas import Occupancy
from tests.unit.sample_rooms import catalog_rooms, make_status

ROOMS = [s.room for s in catalog_rooms()]
BY_ID = {room.id: room for room in ROOMS}


@pytest.mark.parametrize(
    ("item", "feature"),
    [
        ("Projector & screen", "projector"),
        ("Whiteboards", "whiteboard"),
        ("Desktop computers", "computers"),
        ("PC", "computers"),
        ("Microphone & sound system", "microphone"),
        ("HDMI / USB-C connections", "hdmi"),
        ("Network / Ethernet ports", "ethernet"),
        ("Power sockets", "power sockets"),
        ("Monitors", "monitors"),
        ("Desks", "desks"),
        ("3D printer", "3d printer"),
    ],
)
def test_inventory_items_map_to_features(item, feature):
    assert feature_for_item(item) == feature


def test_room_features_come_from_inventory():
    assert room_features(BY_ID["STUR02"]) == {"desks": "4", "power sockets": "6", "projector": "1"}


def test_unlisted_item_means_room_does_not_have_it():
    assert has_feature(BY_ID["STUR01"], "projector") is False


def test_parses_capacity_and_projector():
    req = parse_requirements("Room for 20 people with a projector?", ROOMS)

    assert req.min_capacity == 20
    assert req.features == {"projector"}


def test_beamer_means_projector():
    assert parse_requirements("Is there a room with a beamer?", ROOMS).features == {"projector"}


def test_parses_group_of_and_german_capacity():
    assert parse_requirements("A room for a group of 5").min_capacity == 5
    assert parse_requirements("Raum für 10 Personen").min_capacity == 10


def test_minutes_are_not_capacity():
    assert parse_requirements("A room for 20 minutes").min_capacity is None


def test_plain_question_has_no_requirements():
    assert parse_requirements("Where can I study?", ROOMS).is_empty


def test_unmapped_inventory_item_can_be_asked_for_by_name():
    rooms = [make_status("X1", "Maker Space", Occupancy.FREE, inventory=[("3D printer", "1")]).room]

    assert parse_requirements("Is there a 3D printer?", rooms).features == {"3d printer"}


def test_room_types_come_from_room_data():
    assert parse_requirements("Is any study room free?", ROOMS).room_types == {"study room"}
    assert parse_requirements("Any lab free?", ROOMS).room_types == {"computer lab"}


def test_rooms_named_by_name_or_id():
    assert [r.id for r in mentioned_rooms("Is Study Room 2 free?", ROOMS)] == ["STUR02"]
    assert [r.id for r in mentioned_rooms("What about STUR01?", ROOMS)] == ["STUR01"]


def test_partial_reference_matches_every_room_with_that_name():
    ids = [r.id for r in mentioned_rooms("Is room 1 free?", ROOMS)]

    assert ids == ["SEMR01", "STUR01"]


def test_similar_number_is_not_a_match():
    assert mentioned_rooms("Is Study Room 10 free?", ROOMS) == []
    assert mentions_unknown_room("Is Study Room 10 free?", ROOMS)


def test_unknown_room_reference():
    assert mentions_unknown_room("Is Room 999 free?", ROOMS)
    assert not mentions_unknown_room("Is Lecture Hall 31 free?", ROOMS)
