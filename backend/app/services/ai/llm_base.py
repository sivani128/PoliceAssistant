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


class AIUnavailable(Exception):
    """Every configured drafting model failed (limit used up, outage). Shown to the officer as a 503."""

    def __init__(self, cause: Exception):
        self.rate_limited = getattr(cause, "status_code", None) == 429
        super().__init__(str(cause))


def _retry_after(exc: Exception) -> float | None:
    """Seconds the provider asks us to wait (HTTP 429 Retry-After), if any."""
    resp = getattr(exc, "response", None)
    try:
        v = resp.headers.get("retry-after") if resp is not None else None
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


class FallbackLLMProvider:
    """Tries each provider in order; on any error moves to the next.

    Used so that drafting keeps working when the free Groq limit is used up or the service is down: the same
    key with another model first, then a second provider if one is configured. If every provider is rate
    limited, waits once (up to `max_wait` seconds, as the provider asks) and tries the chain again.
    The result's provider name is marked "(fallback)" when a backup produced it, and is audit-logged."""

    def __init__(self, providers: list, max_wait: int = 20, sleep=None):
        import time
        self.providers = providers
        self.name = providers[0].name
        self.model = providers[0].model
        self._max_wait = max_wait
        self._sleep = sleep or time.sleep

    def _run_chain(self, kw):
        last = None
        for i, p in enumerate(self.providers):
            try:
                r = p.complete_json(**kw)
                if i:
                    r.provider = f"{r.provider} (fallback)"
                return r, None
            except Exception as e:  # noqa: BLE001 - any failure means "try the next one"
                last = e
        return None, last

    def complete_json(self, **kw) -> LLMResult:
        r, err = self._run_chain(kw)
        if r:
            return r
        if getattr(err, "status_code", None) == 429 and self._max_wait > 0:
            self._sleep(min(_retry_after(err) or 10.0, float(self._max_wait)))
            r, err = self._run_chain(kw)
            if r:
                return r
        raise AIUnavailable(err) from err


def _single_provider(s, which: str):
    if which == "openai":
        from app.services.ai.openai_provider import OpenAIProvider
        return OpenAIProvider.from_settings(s)
    if which == "groq":
        from app.services.ai.openai_provider import GroqProvider
        return GroqProvider.from_settings(s)
    if which == "azure":
        from app.services.ai.openai_provider import AzureOpenAIProvider
        return AzureOpenAIProvider.from_settings(s)
    raise ValueError(which)


def get_llm_provider(light: bool = False) -> LLMProvider:
    """light=True: small, frequent tasks (story board, who spoke) try the smaller Groq model first - cheaper, faster,
    and on its own rate limit, so live features do not use up the drafting model's quota."""
    from app.core.config import get_settings
    s = get_settings()
    if s.provider_status()["llm"] == "mock":  # no provider chosen, or its key is not set
        from app.services.ai.mock_provider import MockLLMProvider
        return MockLLMProvider()
    chain = [_single_provider(s, s.llm_provider)]
    if s.llm_provider == "groq":
        from app.services.ai.openai_provider import GroqProvider
        small = [GroqProvider.from_settings(s, m) for m in (x.strip() for x in s.groq_fallback_models.split(","))
                 if m and m != s.groq_model]
        if light and small:
            # live helpers never fall back to the main model, so they cannot use up the quota the statement needs
            return FallbackLLMProvider(small, max_wait=0)
        chain = chain + small
    fb = s.llm_fallback_provider
    if fb != "none" and fb != s.llm_provider and s.has_stt_key(fb):
        chain.append(_single_provider(s, fb))
    return FallbackLLMProvider(chain, max_wait=s.llm_retry_max_wait_seconds)
