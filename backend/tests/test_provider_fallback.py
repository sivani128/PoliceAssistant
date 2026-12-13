import json
from types import SimpleNamespace

from app.services.ai.openai_provider import _ChatJSONProvider


class Err(Exception):
    status_code = 400


class FakeCompletions:
    def __init__(self):
        self.calls = []

    def create(self, **kw):
        self.calls.append(kw)
        if kw["response_format"]["type"] == "json_schema":
            raise Err("json_schema not supported for this model")
        msg = SimpleNamespace(content=json.dumps({"translation": "ok"}))
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def test_falls_back_to_json_object_mode():
    comp = FakeCompletions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=comp))
    r = _ChatJSONProvider(client, "m").complete_json(system="S", user="U", schema={"type": "object"},
                                                     schema_name="x", task="translate")
    assert r.data == {"translation": "ok"}
    assert [c["response_format"]["type"] for c in comp.calls] == ["json_schema", "json_object"]
    assert "JSON schema" in comp.calls[1]["messages"][0]["content"]


def test_groq_reasoning_effort_and_retry_without_it():
    from app.services.ai.openai_provider import GroqProvider

    class Rejects(Exception):
        status_code = 400

    class C:
        def __init__(self, reject_extra):
            self.calls, self.reject_extra = [], reject_extra

        def create(self, **kw):
            self.calls.append(kw)
            if self.reject_extra and "extra_body" in kw:
                raise Rejects("unknown parameter")
            msg = SimpleNamespace(content=json.dumps({"ok": True}))
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    for reject in (False, True):
        comp = C(reject)
        p = GroqProvider(SimpleNamespace(chat=SimpleNamespace(completions=comp)), "openai/gpt-oss-120b")
        r = p.complete_json(system="s", user="{}", schema={"type": "object"}, schema_name="x", task="draft")
        assert r.data == {"ok": True}
        assert comp.calls[0]["extra_body"] == {"reasoning_effort": "medium", "include_reasoning": False}
        if reject:
            assert "extra_body" not in comp.calls[-1]
    comp = C(False)
    GroqProvider(SimpleNamespace(chat=SimpleNamespace(completions=comp)), "openai/gpt-oss-20b").complete_json(
        system="s", user="{}", schema={}, schema_name="x", task="translate")
    assert comp.calls[0]["extra_body"]["reasoning_effort"] == "low"
