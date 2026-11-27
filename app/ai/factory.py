"""Builds the configured assistant. Switch with AI_PROVIDER in .env."""

import logging

from app.ai.base import Assistant
from app.ai.rule_based import RuleBasedAssistant
from app.core.config import Settings

logger = logging.getLogger(__name__)


def build_assistant(settings: Settings) -> Assistant:
    if settings.ai_provider == "anthropic":
        try:
            from app.ai.anthropic_assistant import AnthropicAssistant

            return AnthropicAssistant(model=settings.ai_model)
        except Exception as exc:  # missing package or credentials
            logger.error("Cannot start Anthropic assistant (%s); using rule-based.", exc)
    return RuleBasedAssistant()
