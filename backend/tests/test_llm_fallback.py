from app.services.ai.llm_base import AIUnavailable, FallbackLLMProvider, LLMResult


class RateLimited(Exception):
    status_code = 429


class Down(Exception):
    status_code = 503


class P:
    def __init__(self, name, model, errors=()):
        self.name, self.model, self.errors, self.calls = name, model, list(errors), 0

    def complete_json(self, **kw):
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return LLMResult(data={"ok": self.model}, provider=self.name, model=self.model, latency_ms=1)


KW = dict(system="s", user="u", schema={}, schema_name="x", task="draft")


def test_primary_used_when_ok():
    a, b = P("groq", "120b"), P("groq", "20b")
    r = FallbackLLMProvider([a, b]).complete_json(**KW)
    assert r.model == "120b" and r.provider == "groq" and b.calls == 0


def test_switches_model_when_limit_used_up():
    a, b = P("groq", "120b", [RateLimited()]), P("groq", "20b")
    r = FallbackLLMProvider([a, b]).complete_json(**KW)
    assert r.model == "20b" and r.provider == "groq (fallback)"


def test_switches_when_service_down():
    a, b = P("groq", "120b", [Down()]), P("openai", "gpt")
    r = FallbackLLMProvider([a, b]).complete_json(**KW)
    assert r.provider == "openai (fallback)"


def test_waits_once_when_everything_rate_limited():
    slept = []
    a, b = P("groq", "120b", [RateLimited()]), P("groq", "20b", [RateLimited()])
    r = FallbackLLMProvider([a, b], max_wait=5, sleep=slept.append).complete_json(**KW)
    assert slept == [5.0] and r.model == "120b" and r.provider == "groq"


def test_raises_when_all_fail():
    a, b = P("groq", "120b", [Down(), Down()]), P("groq", "20b", [Down(), Down()])
    try:
        FallbackLLMProvider([a, b], sleep=lambda s: None).complete_json(**KW)
        assert False
    except AIUnavailable as e:
        assert not e.rate_limited and isinstance(e.__cause__, Down)


def test_rate_limit_reported_after_wait():
    a = P("groq", "120b", [RateLimited(), RateLimited()])
    try:
        FallbackLLMProvider([a], max_wait=1, sleep=lambda s: None).complete_json(**KW)
        assert False
    except AIUnavailable as e:
        assert e.rate_limited
