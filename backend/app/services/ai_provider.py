"""AI provider abstraction (Phase 19 spec §56-61, §94-99, §135). Same shape
as `PaymentProvider`/`RoutingProvider` elsewhere in this codebase: an
interface plus the one concrete implementation that actually ships,
`RuleBasedFallbackProvider` — there is no real LLM integration in this
build (no API key, no external AI dependency configured anywhere in this
project — confirmed absent, see docs/database.md §21). This is not a
placeholder standing in for a "real" provider that got cut for time; it
*is* the deliverable spec §59/§135 explicitly ask for: "AI unavailable ->
simple moving average" / "AI failure -> rule-based system... system never
crash." Every AI-adjacent feature in this phase (forecasting, price
recommendation, the admin assistant) is built entirely on deterministic,
inspectable logic that runs whether or not a real model is ever plugged in
— swapping in a real provider later means implementing this same
`AIProvider` interface, not restructuring any caller.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class AIAnswer:
    text: str
    model_name: str
    confidence: float | None = None  # spec §132 — None where a fallback has no meaningful score


class AIProvider(ABC):
    @abstractmethod
    def is_available(self) -> bool: ...

    @abstractmethod
    def answer(self, prompt: str) -> AIAnswer: ...


class RuleBasedFallbackProvider(AIProvider):
    """Always available (spec §59/§135's whole point). `answer()` is not
    used directly by callers that have their own deterministic logic
    (forecast/price-intelligence/recommendations) — those never touch this
    class at all. It exists for the admin-assistant's catch-all path, where
    no known question pattern matched (see `AIAssistantService`)."""

    def is_available(self) -> bool:
        return True

    def answer(self, prompt: str) -> AIAnswer:
        return AIAnswer(
            text=(
                "Bu savolni tushunmadim. Hozircha faqat oldindan belgilangan "
                'savollarga javob bera olaman (masalan: "Bugun GMV qancha?", '
                '"Eng ko\'p sotilgan product qaysi?").'
            ),
            model_name="rule_based_fallback",
            confidence=None,
        )


def get_ai_provider() -> AIProvider:
    """Single seam a future real integration replaces — everything else in
    this phase depends on this function, not on `RuleBasedFallbackProvider`
    directly."""
    return RuleBasedFallbackProvider()
