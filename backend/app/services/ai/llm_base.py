from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class LLMResult:
    data: dict
    provider: str
    model: str
    latency_ms: int


class LLMProvider(Protocol):
    name: str
    model: str

    def complete_json(self, *, system: str, user: str, schema: dict, schema_name: str, task: str) -> LLMResult:
        """Return JSON conforming to `schema`. Implementations must use temperature 0.

        `task` ("draft" | "translate") lets the mock provider behave sensibly.
        """
        ...


def get_llm_provider() -> LLMProvider:
    from app.core.config import get_settings
    s = get_settings()
    if s.provider_status()["llm"] == "mock":  # no provider chosen, or its key is not set
        from app.services.ai.mock_provider import MockLLMProvider
        return MockLLMProvider()
    if s.llm_provider == "openai":
        from app.services.ai.openai_provider import OpenAIProvider
        return OpenAIProvider.from_settings(s)
    if s.llm_provider == "groq":
        from app.services.ai.openai_provider import GroqProvider
        return GroqProvider.from_settings(s)
    if s.llm_provider == "azure":
        from app.services.ai.openai_provider import AzureOpenAIProvider
        return AzureOpenAIProvider.from_settings(s)
    from app.services.ai.mock_provider import MockLLMProvider
    return MockLLMProvider()
