"""The assistant offers rooms the room board just released (nobody showed up)."""

from datetime import UTC, datetime

from app.ai.ollama_assistant import OllamaAssistant
from app.ai.prompt import build_context
from app.ai.rule_based import RuleBasedAssistant
from app.models.schemas import Occupancy, RoomStatus
from tests.unit.sample_rooms import catalog_rooms

RELEASED_AT = datetime(2026, 11, 28, 9, 1, tzinfo=UTC)


def released(rooms: list[RoomStatus], room_id: str, occupancy: Occupancy) -> list[RoomStatus]:
    return [
        r.model_copy(update={"ghost_released_at": RELEASED_AT, "occupancy": occupancy})
        if r.room.id == room_id
        else r
        for r in rooms
    ]


def test_general_question_offers_just_released_room():
    rooms = released(catalog_rooms(), "STUR02", Occupancy.FREE)

    result = RuleBasedAssistant().answer("Where can I study?", rooms)

    assert result.answer.startswith("Study Room 2 was just released: nobody showed up")
    assert "Want to book it?" in result.answer
    assert "STUR02" in [r.room_id for r in result.recommendations]


def test_released_room_without_presence_data_is_offered_but_not_called_free():
    rooms = released(catalog_rooms(), "STUR02", Occupancy.UNKNOWN)

    result = RuleBasedAssistant().answer("Where can I study?", rooms)

    assert "Study Room 2 was just released" in result.answer
    assert "Study Room 2 is free" not in result.answer


def test_released_room_someone_walked_into_is_not_offered():
    rooms = released(catalog_rooms(), "STUR02", Occupancy.OCCUPIED)

    result = RuleBasedAssistant().answer("Where can I study?", rooms)

    assert "just released" not in result.answer


def test_released_room_must_fit_requirements():
    rooms = released(catalog_rooms(), "STUR02", Occupancy.FREE)  # seats 8

    result = RuleBasedAssistant().answer("A room for 40 people?", rooms)

    assert "just released" not in result.answer


def test_named_released_room_says_so():
    rooms = released(catalog_rooms(), "STUR02", Occupancy.FREE)

    result = RuleBasedAssistant().answer("What about Study Room 2?", rooms)

    assert "Study Room 2 was just released" in result.answer


def test_no_release_notice_without_released_rooms():
    result = RuleBasedAssistant().answer("Where can I study?", catalog_rooms())

    assert "just released" not in result.answer


def test_llm_context_flags_release_without_booking_details():
    rooms = released(catalog_rooms(), "STUR02", Occupancy.FREE)

    context = build_context(rooms, [], allowed_ids=["STUR02"])

    assert context["rooms"][0]["just_released_no_show"] is True


def test_ollama_falls_back_to_release_notice_when_offline():
    def offline(url: str, payload: dict, timeout: float) -> dict:
        raise OSError("connection refused")

    rooms = released(catalog_rooms(), "STUR02", Occupancy.FREE)
    assistant = OllamaAssistant("http://127.0.0.1:11434", "test", post=offline)

    result = assistant.answer("Where can I study?", rooms)

    assert "Study Room 2 was just released" in result.answer
