"""The Ollama adapter must stay consistent with the rule-based recommendations
and the rooms' listed equipment, never send booking titles, and degrade to the
rule-based answer on any problem. No network calls: the HTTP call is a fake."""

import json
import urllib.error
from datetime import UTC, datetime, timedelta

from app.ai.ollama_assistant import OllamaAssistant
from app.ai.rule_based import RuleBasedAssistant
from app.models.schemas import Booking, Occupancy
from tests.unit.sample_rooms import make_status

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


class FakePost:
    """Stands in for the HTTP call; records what would have been sent."""

    def __init__(self, reply: object = None, error: Exception | None = None) -> None:
        self.reply = reply
        self.error = error
        self.calls: list[tuple[str, dict, float]] = []

    def __call__(self, url: str, payload: dict, timeout: float) -> object:
        self.calls.append((url, payload, timeout))
        if self.error is not None:
            raise self.error
        return self.reply


def _assistant(post: FakePost) -> OllamaAssistant:
    return OllamaAssistant("http://127.0.0.1:11434", "llama3.2:3b", 5.0, post=post)


def _ask(content: str, question: str = QUESTION):
    post = FakePost({"message": {"role": "assistant", "content": content}, "done": True})
    return _assistant(post).answer(question, ROOMS), post


def test_falls_back_when_ollama_is_not_running():
    post = FakePost(error=urllib.error.URLError("connection refused"))

    result = _assistant(post).answer(QUESTION, ROOMS)

    assert result.assistant == "rule_based"
    assert "Study Room 1" in result.answer


def test_falls_back_on_timeout():
    result = _assistant(FakePost(error=TimeoutError("timed out"))).answer(QUESTION, ROOMS)

    assert result.assistant == "rule_based"


def test_falls_back_on_unexpected_response_shape():
    result = _assistant(FakePost({"error": "model not found"})).answer(QUESTION, ROOMS)

    assert result.assistant == "rule_based"


def test_calls_local_chat_endpoint_with_model_and_no_streaming():
    _, post = _ask("Head to Study Room 1 - it's free.")

    url, payload, timeout = post.calls[0]
    assert url == "http://127.0.0.1:11434/api/chat"
    assert payload["model"] == "llama3.2:3b"
    assert payload["stream"] is False
    assert payload["think"] is False
    assert timeout == 5.0


def test_sends_inventory_and_statuses_but_never_titles_or_reasons():
    _, post = _ask("Study Room 2 is reserved but not in use.", "Any ghost bookings?")

    sent = json.dumps(post.calls[0][1])
    assert "Lena" not in sent
    assert "Study Group" not in sent
    assert "Booked for" not in sent
    assert "Projector" in sent
    assert "reserved but not in use" in sent
    assert "occupancy_count_is_sample" in sent


def test_uses_model_wording_with_rule_based_recommendations():
    result, _ = _ask("Head to Study Room 1 - it's free right now.")

    assert result.assistant == "ollama"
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

    assert result.assistant == "ollama"


def test_model_only_sees_rooms_it_may_mention():
    _, post = _ask("Study Room 1 is free.")

    message = post.calls[0][1]["messages"][1]["content"]
    assert message.startswith("ALLOWED ROOMS: Study Room 1, Study Room 2\n")
    assert "ALLOWED EQUIPMENT: Desks, Power sockets, Whiteboard, Projector\n" in message
    assert "Lecture Hall 31" not in message
    assert '"other_rooms_by_status": {"in use": 1}' in message


def test_rooms_named_in_the_draft_may_be_repeated():
    result, _ = _ask(
        "I don't know that room. I can tell you about Study Room 1, Study Room 2 and "
        "Lecture Hall 31.",
        "Is Room 999 free?",
    )

    assert result.assistant == "ollama"
    assert result.recommendations == []


def test_reply_label_and_quotes_are_stripped():
    result, _ = _ask('Reply: "Study Room 1 is free right now."')

    assert result.assistant == "ollama"
    assert result.answer == "Study Room 1 is free right now."


def test_empty_reply_falls_back():
    result, _ = _ask("   ")

    assert result.assistant == "rule_based"
