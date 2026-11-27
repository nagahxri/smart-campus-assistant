"""The Claude adapter must degrade to the rule-based answer when the API is
unreachable. No network calls are made: the client is replaced by a fake."""

import pytest

anthropic = pytest.importorskip("anthropic")  # optional extra: uv sync --extra ai

from app.ai.anthropic_assistant import AnthropicAssistant  # noqa: E402
from app.models.schemas import DataSource, Occupancy, Room, RoomStatus  # noqa: E402

ROOMS = [
    RoomStatus(
        room=Room(id="A", name="Room A", building="Main", floor=1, capacity=8),
        occupancy=Occupancy.FREE,
        data_source=DataSource.SIMULATED,
        reason="test",
    )
]


class _FailingMessages:
    def create(self, **kwargs):
        raise anthropic.APIConnectionError(request=None)


class _FakeBeta:
    messages = _FailingMessages()


class _FakeClient:
    beta = _FakeBeta()


def test_falls_back_to_rule_based_when_api_fails(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    assistant = AnthropicAssistant(model="claude-opus-5-5")
    assistant._client = _FakeClient()

    result = assistant.answer("Where can I study?", ROOMS)

    assert result.assistant == "rule_based"
    assert "Room A" in result.answer
