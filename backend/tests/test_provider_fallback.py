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
