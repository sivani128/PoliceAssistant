"""Story board: Who / What / When / Where / How / Witnesses, filled from the conversation so far.

Each slot carries the complainant's exact words (quote). A quote that cannot be found in the conversation is dropped,
so the board never shows something that was not said. "When" also gets the calendar date worked out by code
(dates.py) from words like "2 days ago". Who-spoke labels each utterance as officer / complainant / someone else
from its wording, for the voice lanes on the record page.
"""
from __future__ import annotations

import json

from app.services.ai import dates
from app.services.ai.fact_guard import quote_in
from app.services.ai.llm_base import LLMProvider
from app.services.lexicon import SUPPORTED_NARRATION_LANGUAGES

SLOTS = ["who", "what", "when", "where", "how", "witnesses"]

STORY_SYSTEM = """You help a police officer in India see, at a glance, which basic facts of a complaint have been
said so far. Input: conversation turns in {language_name} (questions by the officer may be mixed in).
For each of these six slots, fill it ONLY if the COMPLAINANT (or the person with them) actually said it:
- who: the OTHER people involved - never the complainant themself. The person harmed if it is not the complainant
  (e.g. "son Sonu"), the suspect(s) (e.g. "unknown man on a bike"), anyone else present. Give each with a role,
  e.g. "Victim: son Sonu; Suspect: unknown man" (up to 15 words). Use the names and relations exactly as said.
- what: what happened (theft, lost, missing person, assault, fraud...)
- when: date or day and time of the incident, as said
- where: place of the incident, as said
- how: how it happened (the sequence or method)
- witnesses: anyone who saw it
For a filled slot give "value": a very short note (at most 8 words; "who" up to 15) in {language_name}, and "quote": the exact words
copied from one turn that support it - copied character for character in the turn's OWN language and script, never
translated, even when that turn is in another language than {language_name}. If a slot was not said, leave value and quote empty. Never guess.
Return JSON {{"slots": [{{"key": "...", "value": "...", "quote": "..."}}]}} with all six keys."""

STORY_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["slots"],
    "properties": {"slots": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["key", "value", "quote"],
        "properties": {"key": {"type": "string", "enum": SLOTS}, "value": {"type": "string"},
                       "quote": {"type": "string"}}}}},
}

WHO_SYSTEM = """In a police station in India, an officer is taking down a complaint. Several people may speak.
Given ONE short utterance (and the few before it, for context), say who most likely said it:
"officer" = asks questions or gives instructions; "complainant" = tells their own story in the first person;
"other" = someone with the complainant (talks about the complainant in the third person, interrupts, argues).
Return JSON {"who": "officer" | "complainant" | "other", "sure": true | false}."""

WHO_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["who", "sure"],
    "properties": {"who": {"type": "string", "enum": ["officer", "complainant", "other"]}, "sure": {"type": "boolean"}},
}


MAX_CHARS = 7000      # keeps each refresh small (free-tier token limits, cost); the opening and the latest words matter most


def _clip(text: str, i: int, n: int) -> str:
    """Long recordings: keep the start of the first turn and the end of the last one; middle turns are shortened."""
    per = max(600, MAX_CHARS // max(n, 1))
    if len(text) <= per:
        return text
    if i == n - 1:
        return text[-per:]
    return text[:per]


def build(provider: LLMProvider, turns: list[dict], language: str) -> list[dict]:
    """[{key, value, quote, segment_id, date?}] for all six slots; empty value = not said yet."""
    empty = [{"key": k, "value": "", "quote": "", "segment_id": None} for k in SLOTS]
    if not turns or not any(t["text"].strip() for t in turns):
        return empty
    user = json.dumps({"turns": [{"id": f"S{i + 1}", "speaker": t["speaker"], "text": _clip(t["text"], i, len(turns))}
                                 for i, t in enumerate(turns)]}, ensure_ascii=False)
    r = provider.complete_json(system=STORY_SYSTEM.format(language_name=SUPPORTED_NARRATION_LANGUAGES.get(language, language)),
                               user=user, schema=STORY_SCHEMA, schema_name="story_board", task="storyboard")
    got = {s.get("key"): s for s in r.data.get("slots", []) if isinstance(s, dict)}
    out = []
    for k in SLOTS:
        s = got.get(k) or {}
        value, quote = str(s.get("value") or "").strip()[:120], str(s.get("quote") or "").strip()[:300]
        src = next((t for t in turns if quote and quote_in(quote, t["text"])), None) or \
            next((t for t in turns if quote and len(quote) >= 6 and quote_in(quote, t["text"], threshold=0.65)), None)
        if not value or not src:                       # not said, or words not found in the conversation
            out.append({"key": k, "value": "", "quote": "", "segment_id": None})
            continue
        slot = {"key": k, "value": value, "quote": quote, "segment_id": src["id"]}
        if k == "when":
            d = dates.resolve(quote, src.get("said_at"))
            if d:
                slot["date"] = {"display": d["display"], "weekday": d["weekday"], "approximate": d["approximate"]}
        out.append(slot)
    return out


def who_spoke(provider: LLMProvider, text: str, before: list[str]) -> dict:
    user = json.dumps({"before": [b[-300:] for b in before[-3:]], "utterance": text[-600:]}, ensure_ascii=False)
    r = provider.complete_json(system=WHO_SYSTEM, user=user, schema=WHO_SCHEMA, schema_name="who_spoke", task="who_spoke")
    who = r.data.get("who")
    return {"who": who if who in ("officer", "complainant", "other") else "complainant",
            "sure": bool(r.data.get("sure")) and who in ("officer", "complainant", "other")}
