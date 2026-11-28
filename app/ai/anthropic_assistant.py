"""Claude-backed assistant (optional). Enable with AI_PROVIDER=anthropic.

Requires `uv sync --extra ai` and ANTHROPIC_API_KEY in your own .env.
Recommendations are computed deterministically by the rule-based assistant;
Claude only phrases the answer, grounded in a privacy-safe view of the room
data (see app/ai/prompt.py). If the API call fails, Claude refuses, or the
reply names other rooms or equipment the rooms don't list, we return the
rule-based answer so the demo keeps working and never contradicts the room cards.
"""

import logging

from app.ai.base import Assistant
from app.ai.prompt import (
    SYSTEM_PROMPT,
    build_context,
    build_user_message,
    mentions_only_listed_features,
    mentions_only_recommended,
)
from app.ai.room_facts import mentioned_rooms, parse_requirements
from app.ai.rule_based import RuleBasedAssistant
from app.models.schemas import AskResponse, RoomStatus

logger = logging.getLogger(__name__)


class AnthropicAssistant(Assistant):
    name = "anthropic"

    def __init__(self, model: str, api_key: str) -> None:
        import anthropic  # imported lazily: optional dependency

        self._anthropic = anthropic
        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model
        self._fallback = RuleBasedAssistant()

    def answer(self, question: str, rooms: list[RoomStatus]) -> AskResponse:
        base = self._fallback.answer(question, rooms)
        all_rooms = [r.room for r in rooms]
        requirements = parse_requirements(question, all_rooms)
        asked_about = mentioned_rooms(question, all_rooms)
        context = build_context(rooms, base.recommendations, requirements, asked_about)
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
                    {
                        "role": "user",
                        "content": build_user_message(question, context, base.answer),
                    }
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
        allowed_ids = [r.room_id for r in base.recommendations]
        allowed_ids += [room.id for room in asked_about if room.id not in allowed_ids]
        if not mentions_only_recommended(text, rooms, allowed_ids):
            logger.warning("Claude answer named other rooms; using rule-based answer.")
            return base
        allowed_rooms = [room for room in all_rooms if room.id in allowed_ids]
        if not mentions_only_listed_features(text, allowed_rooms, requirements):
            logger.warning("Claude answer named unlisted equipment; using rule-based answer.")
            return base
        return base.model_copy(update={"answer": text, "assistant": self.name})
