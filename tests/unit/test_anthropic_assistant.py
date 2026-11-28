"""The Claude adapter must stay consistent with the rule-based recommendations
and the rooms' listed equipment, never send booking titles, and degrade to the
rule-based answer on any problem. No network calls: the client is a fake."""

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

anthropic = pytest.importorskip("anthropic")  # optional extra: uv sync --extra ai

from app.ai.anthropic_assistant import AnthropicAssistant  # noqa: E402
from app.ai.rule_based import RuleBasedAssistant  # noqa: E402
from app.models.schemas import Booking, Occupancy  # noqa: E402
from tests.unit.sample_rooms import make_status  # noqa: E402

NOW = datetime(2026, 11, 28, 9, 0, tzinfo=UTC)
TITLE = "Study Group - Lena Mustermann"

ROOMS = [
    make_status(
        "STUR01",
        "Study Room 1",
        Occupancy.FREE,
        14,
        "Study room",
        [("Desks", "6"), ("Power sockets", "8"), ("Whiteboard", "1")],
        occupancy_count=0,
    ),
    make_status(
        "STUR02",
        "Study Room 2",
        Occupancy.GHOST_BOOKING,
        8,
        "Study room",
        [("Desks", "4"), ("Power sockets", "6"), ("Projector", "1")],
        occupancy_count=0,
        booking=Booking(room_id="STUR02", title=TITLE, start=NOW, end=NOW + timedelta(hours=1)),
        reason=f"Booked for '{TITLE}', but nobody is detected.",
    ),
    make_status(
        "LECH31",
        "Lecture Hall 31",
        Occupancy.OCCUPIED,
        50,
        "Lecture hall",
        [("Projector & screen", "1"), ("Microphone & sound system", "1 set")],
        occupancy_count=32,
    ),
]
QUESTION = "Where can I study?"


class _Block:
    type = "text"

    def __init__(self, text: str) -> None:
        self.text = text


class _Response:
    def __init__(self, text: str, stop_reason: str = "end_turn") -> None:
        self.content = [_Block(text)] if text else []
        self.stop_reason = stop_reason


class _FakeMessages:
    def __init__(self, response: _Response | None = None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


def _assistant(messages: _FakeMessages) -> AnthropicAssistant:
    assistant = AnthropicAssistant(model="claude-opus-5-5", api_key="test-not-a-real-key")
    assistant._client = SimpleNamespace(beta=SimpleNamespace(messages=messages))
    return assistant


def _ask(reply: str, question: str = QUESTION, stop_reason: str = "end_turn"):
    messages = _FakeMessages(_Response(reply, stop_reason))
    return _assistant(messages).answer(question, ROOMS), messages


def test_falls_back_to_rule_based_when_api_fails():
    messages = _FakeMessages(error=anthropic.APIConnectionError(request=None))

    result = _assistant(messages).answer(QUESTION, ROOMS)

    assert result.assistant == "rule_based"
    assert "Study Room 1" in result.answer


def test_sends_inventory_and_statuses_but_never_titles_or_reasons():
    _, messages = _ask("Study Room 2 is reserved but not in use.", "Any ghost bookings?")

    sent = json.dumps(messages.calls[0])
    assert "Lena" not in sent
    assert "Study Group" not in sent
    assert "Booked for" not in sent
    assert "Projector" in sent
    assert "reserved but not in use" in sent
    assert "occupancy_count_is_sample" in sent


def test_uses_claude_wording_with_rule_based_recommendations():
    result, _ = _ask("Head to Study Room 1 - it's free right now.")

    assert result.assistant == "anthropic"
    assert result.answer == "Head to Study Room 1 - it's free right now."
    assert result.recommendations == RuleBasedAssistant().answer(QUESTION, ROOMS).recommendations


def test_answer_naming_a_non_recommended_room_falls_back():
    result, _ = _ask("Study Room 1 or Lecture Hall 31 are both fine.")

    assert result.assistant == "rule_based"


def test_answer_skipping_the_top_recommendation_falls_back():
    result, _ = _ask("Study Room 2 looks empty.")

    assert result.assistant == "rule_based"


def test_answer_claiming_unlisted_equipment_falls_back():
    result, _ = _ask("Study Room 1 is free and even has a microphone.")

    assert result.assistant == "rule_based"


def test_true_negative_about_requested_equipment_is_kept():
    result, _ = _ask("No, Study Room 1 has no projector.", "Does Study Room 1 have a projector?")

    assert result.assistant == "anthropic"


def test_refusal_falls_back():
    result, _ = _ask("I can't help with that.", stop_reason="refusal")

    assert result.assistant == "rule_based"


def test_empty_reply_falls_back():
    result, _ = _ask("")

    assert result.assistant == "rule_based"
