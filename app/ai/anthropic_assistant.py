"""Claude-backed assistant (optional). Enable with AI_PROVIDER=anthropic.

Requires `uv sync --extra ai` and an ANTHROPIC_API_KEY in your own .env.
Recommendations are computed deterministically by the rule-based assistant;
Claude only phrases the answer, grounded in the room data we pass in. If the
API call fails, we fall back to the rule-based answer so the demo keeps working.
"""

import json
import logging

from app.ai.base import Assistant
from app.ai.rule_based import RuleBasedAssistant
from app.models.schemas import AskResponse, RoomStatus

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are a campus room assistant for students and staff. Answer in 1-3 short sentences "
    "using ONLY the JSON room data provided. Status values: free, occupied, ghost_booking "
    "(booked but nobody detected), unknown (no sensor data - never call these free). "
    "If any data_source is 'simulated', do not describe the readings as real sensor data."
)


class AnthropicAssistant(Assistant):
    name = "anthropic"

    def __init__(self, model: str) -> None:
        import anthropic  # imported lazily: optional dependency

        self._anthropic = anthropic
        self._client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
        self._model = model
        self._fallback = RuleBasedAssistant()

    def answer(self, question: str, rooms: list[RoomStatus]) -> AskResponse:
        base = self._fallback.answer(question, rooms)
        room_data = json.dumps([r.model_dump(mode="json") for r in rooms])
        try:
            response = self._client.beta.messages.create(
                model=self._model,
                max_tokens=1024,
                system=SYSTEM_PROMPT,
                output_config={"effort": "low"},
                # Server-side fallback if the model declines a request.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                messages=[
                    {"role": "user", "content": f"Room data:\n{room_data}\n\nQuestion: {question}"}
                ],
            )
        except self._anthropic.APIError as exc:
            logger.warning("Anthropic API call failed, using rule-based answer: %s", exc)
            return base
        if response.stop_reason == "refusal":
            return base
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if not text:
            return base
        return base.model_copy(update={"answer": text, "assistant": self.name})
