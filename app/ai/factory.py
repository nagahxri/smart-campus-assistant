"""Builds the configured assistant. Switch with AI_PROVIDER in .env."""

import logging

from app.ai.base import Assistant
from app.ai.rule_based import RuleBasedAssistant
from app.core.config import Settings

logger = logging.getLogger(__name__)


def build_assistant(settings: Settings) -> Assistant:
    if settings.ai_provider == "ollama":
        from app.ai.ollama_assistant import OllamaAssistant

        try:
            return OllamaAssistant(
                base_url=settings.ollama_url,
                model=settings.ollama_model,
                timeout_seconds=settings.ollama_timeout_seconds,
            )
        except ValueError as exc:
            logger.error("Cannot start Ollama assistant (%s); using rule-based.", exc)
    return RuleBasedAssistant()
