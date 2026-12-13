"""English copy of long recordings: translated in pieces; failures retried; Urdu never shown as English."""
import json

from app.services.ai import translation as tr
from app.services.ai.llm_base import LLMResult


class Prov:
    def __init__(self, name, fail_batch=False, urdu=False, max_items=None):
        self.name, self.fail_batch, self.urdu, self.max_items, self.calls = name, fail_batch, urdu, max_items, []

    def _en(self, text):
        return "مجھے" if self.urdu else f"EN({len(text)})"

    def complete_json(self, *, system, user, schema, schema_name, task):
        self.calls.append(task)
        p = json.loads(user)
        if task == "translate_turns":
            if self.fail_batch:
                raise RuntimeError("rate limited")
            items = p["turns"][: self.max_items] if self.max_items else p["turns"]
            data = {"turns": [{"id": t["id"], "translation": self._en(t["text"])} for t in items]}
        else:
            data = {"translation": self._en(p["text"])}
        return LLMResult(data=data, provider=self.name, model=self.name, latency_ms=1)


LONG = "मेरी बाइक चोरी हो गई थी और मैं बहुत परेशान था। " * 40          # one recording, about 1,900 characters


def test_long_turn_is_split_and_joined():
    light = Prov("light")
    out, _ = tr.turns_to_english(light, [{"id": "a", "speaker": "conversation", "text": LONG}], "hi")
    assert out[0]["text"].count("EN(") >= 4 and not [f for f in out[0]["flags"] if f["code"].endswith("CONVERTED")]


def test_backup_model_used_when_small_model_fails():
    light, big = Prov("light", fail_batch=True), Prov("big")
    out, _ = tr.turns_to_english(light, [{"id": "a", "speaker": "conversation", "text": "मेरी बाइक चोरी हो गई।"}], "hi",
                                 backup=big)
    assert out[0]["text"].startswith("EN(") and "translate_turns" in big.calls


def test_pieces_missing_from_answer_are_retried_one_by_one():
    light = Prov("light", max_items=1)
    out, _ = tr.turns_to_english(light, [{"id": "a", "speaker": "c", "text": LONG}], "hi")
    assert "EN(" in out[0]["text"] and not [f for f in out[0]["flags"] if f["code"].endswith("CONVERTED")]


def test_urdu_answer_is_not_shown_as_english():
    out, _ = tr.turns_to_english(Prov("light", urdu=True), [{"id": "a", "speaker": "c", "text": "मुझे पता है।"}], "hi",
                                 backup=Prov("big", urdu=True))
    assert out[0]["text"] == "" and out[0]["flags"][0]["code"] == "NOT_CONVERTED"
