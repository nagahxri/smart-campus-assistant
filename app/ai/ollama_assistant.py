"""Local LLM assistant via Ollama (optional). Enable with AI_PROVIDER=ollama.

Requires Ollama running on the machine (https://ollama.com) with the model
pulled, e.g. `ollama pull llama3.2:3b`. No API key, no cloud and no extra
Python package: the HTTP API is called with the standard library.
Recommendations are computed by the rule-based assistant; the model only
phrases the answer, grounded in a privacy-safe view of the room data (see
app/ai/prompt.py). If Ollama is not running, times out, or the reply names
other rooms or equipment the rooms don't list, we return the rule-based answer.
"""

import json
import logging
import re
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit

from app.ai.base import Assistant
from app.ai.prompt import (
    SYSTEM_PROMPT,
    allowed_equipment,
    allowed_room_ids,
    build_context,
    build_user_message,
    mentions_only_listed_features,
    mentions_only_recommended,
)
from app.ai.room_facts import mentioned_rooms, parse_requirements
from app.ai.rule_based import RuleBasedAssistant
from app.models.schemas import AskResponse, RoomStatus

logger = logging.getLogger(__name__)

PostJson = Callable[[str, dict, float], dict]

_REPLY_PREFIX = re.compile(r"^\s*(?:reply|answer)\s*:\s*", re.IGNORECASE)


def _clean(content: str) -> str:
    """Drop wrappers small models like to add: a 'Reply:' label or surrounding quotes."""
    text = _REPLY_PREFIX.sub("", content.strip())
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    return text.strip()


def post_json(url: str, payload: dict, timeout: float) -> dict:
    # Scheme is restricted to http/https in OllamaAssistant.__init__.
    request = urllib.request.Request(  # noqa: S310
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
        return json.loads(response.read().decode("utf-8"))


class OllamaAssistant(Assistant):
    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float = 30.0,
        post: PostJson = post_json,
    ) -> None:
        if urlsplit(base_url).scheme not in ("http", "https"):
            raise ValueError(f"OLLAMA_URL must start with http:// or https://, got {base_url!r}")
        self._chat_url = base_url.rstrip("/") + "/api/chat"
        self._model = model
        self._timeout = timeout_seconds
        self._post = post
        self._fallback = RuleBasedAssistant()

    def answer(self, question: str, rooms: list[RoomStatus]) -> AskResponse:
        base = self._fallback.answer(question, rooms)
        all_rooms = [r.room for r in rooms]
        requirements = parse_requirements(question, all_rooms)
        asked_about = mentioned_rooms(question, all_rooms)
        allowed_ids = allowed_room_ids(base, asked_about, rooms)
        by_id = {room.id: room for room in all_rooms}
        allowed_rooms = [by_id[room_id] for room_id in allowed_ids]
        context = build_context(rooms, base.recommendations, requirements, allowed_ids)
        message = build_user_message(
            question,
            context,
            base.answer,
            allowed_rooms,
            allowed_equipment(allowed_rooms, requirements),
        )
        payload = {
            "model": self._model,
            "stream": False,
            # Skip the reasoning phase of thinking models (e.g. Qwen 3): it is slow and its
            # text would fail the room/equipment checks. Non-thinking models ignore it.
            "think": False,
            # Low temperature: rephrase the draft, don't get creative. num_predict caps
            # length (1-3 sentences) so small models answer within the timeout.
            "options": {"temperature": 0.1, "num_predict": 200},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": message},
            ],
        }
        try:
            data = self._post(self._chat_url, payload, self._timeout)
        except (OSError, ValueError) as exc:  # connection refused, timeout, HTTP error, bad JSON
            logger.warning("Ollama request failed, using rule-based answer: %s", exc)
            return base
        message = data.get("message") if isinstance(data, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        text = _clean(content) if isinstance(content, str) else ""
        if not text:
            return base
        if not mentions_only_recommended(text, rooms, allowed_ids):
            logger.warning("Ollama answer named other rooms; using rule-based answer.")
            return base
        if not mentions_only_listed_features(text, allowed_rooms, requirements):
            logger.warning("Ollama answer named unlisted equipment; using rule-based answer.")
            return base
        return base.model_copy(update={"answer": text, "assistant": self.name})
