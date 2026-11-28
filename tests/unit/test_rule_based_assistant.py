from app.ai.rule_based import RuleBasedAssistant
from app.models.schemas import DataSource, Occupancy
from tests.unit.sample_rooms import catalog_rooms, make_status


def ask(question: str, rooms=None):
    return RuleBasedAssistant().answer(question, catalog_rooms() if rooms is None else rooms)


def ids(result) -> list[str]:
    return [r.room_id for r in result.recommendations]


def test_recommends_smallest_free_room():
    rooms = [
        make_status("SR-AL", "Room Alpha", Occupancy.FREE, 30),
        make_status("SR-BE", "Room Beta", Occupancy.FREE, 8),
        make_status("SR-GA", "Room Gamma", Occupancy.OCCUPIED),
    ]

    result = ask("Where can I study?", rooms)

    assert "Room Beta" in result.answer
    assert ids(result)[0] == "SR-BE"
    assert result.data_sources == [DataSource.SIMULATED]


def test_reports_ghost_bookings_with_card_wording():
    result = ask("Any ghost bookings?")

    assert ids(result) == ["STUR02"]
    assert "reserved but not in use" in result.answer


def test_mentions_rooms_without_data():
    result = ask("Where can I study?", [make_status("SR-AL", "Room Alpha", Occupancy.UNKNOWN)])

    assert "No sensor data" in result.answer
    assert result.recommendations == []


def test_named_room_with_requested_feature():
    result = ask("Does Study Room 2 have a projector?")

    assert "Yes, Study Room 2 has projector (1)." in result.answer
    assert "reserved but not in use" in result.answer
    assert ids(result) == ["STUR02"]


def test_named_room_without_requested_feature():
    result = ask("Does Study Room 1 have a projector?")

    assert "No, Study Room 1 has no projector listed." in result.answer
    assert ids(result) == ["STUR01"]


def test_named_room_lists_status_count_and_equipment():
    result = ask("Tell me about Lecture Hall 31")

    assert "is in use (32 people, sample count)" in result.answer
    assert "Microphone & sound system (1 set)" in result.answer
    assert ids(result) == ["LECH31"]


def test_unknown_room_is_not_invented():
    result = ask("Is Room 999 free?")

    assert result.answer.startswith("I don't know that room.")
    assert "Study Room 1" in result.answer
    assert result.recommendations == []


def test_lists_rooms_in_use_with_sample_counts():
    result = ask("Which rooms are in use?")

    assert ids(result) == ["LECH31", "SEMR01", "CLAB01"]
    assert "sample count" in result.answer


def test_filters_by_feature():
    result = ask("Free room with a projector?")

    assert "couldn't find a free room with projector" in result.answer
    assert ids(result) == ["STUR02"]


def test_filters_by_capacity():
    result = ask("A room for 10 people, please")

    assert ids(result) == ["STUR01"]
    assert "Seats 14" in result.recommendations[0].note


def test_filters_by_room_type():
    assert ids(ask("Is any study room free?")) == ["STUR01", "STUR02"]
    assert "couldn't find a free computer lab" in ask("Any lab free?").answer


def test_says_when_no_room_lists_a_feature():
    result = ask("Room with a projector?", [make_status("SR-AL", "Room Alpha", Occupancy.FREE)])

    assert "No room lists projector in its equipment." in result.answer
    assert result.recommendations == []


def test_unavailable_rooms_are_never_recommended():
    rooms = catalog_rooms(unknown=True)

    general = ask("Where can I study?", rooms)
    named = ask("Is Study Room 1 free?", rooms)

    assert general.recommendations == []
    assert general.answer.startswith("I couldn't find a free room")
    assert named.recommendations == []
    assert "I have no sensor data for Study Room 1" in named.answer
