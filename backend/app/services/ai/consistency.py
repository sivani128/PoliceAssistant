"""Detects where the complainant's own statements differ, so the officer can ask her to clarify.

The LLM proposes differences; every proposal must quote BOTH statements from the complainant's own
turns, and both quotes are verified against the transcript. Unverifiable proposals are discarded, so
the assistant cannot invent a contradiction. The officer resolves each alert ("clarified" /
"not an issue"); the assistant never decides who is right.
"""
from __future__ import annotations

import hashlib
import json

from app.services.ai import fact_guard as fg
from app.services.ai.drafting import STATEMENT_SPEAKERS
from app.services.ai.llm_base import LLMProvider
from app.services.ai.prompts import CONSISTENCY_PROMPT_VERSION, CONSISTENCY_SCHEMA, CONSISTENCY_SYSTEM
from app.services.lexicon import SUPPORTED_NARRATION_LANGUAGES

ALERT_STATUSES = {"open", "clarified", "not_an_issue"}


def alert_id(quote_a: str, quote_b: str) -> str:
    a, b = sorted([" ".join(fg._quote_tokens(quote_a)), " ".join(fg._quote_tokens(quote_b))])
    return hashlib.sha1(f"{a}|{b}".encode()).hexdigest()[:12]


def check(provider: LLMProvider, language: str, turns: list[dict]) -> tuple[list[dict], dict | None]:
    """turns: ordered [{id, speaker, text}]. Returns (verified_alerts, model_info)."""
    complainant = [t for t in turns if t["speaker"] in STATEMENT_SPEAKERS and t["text"].strip()]
    if not complainant:
        return [], None
    alias = {f"S{i + 1}": t for i, t in enumerate(turns)}
    payload = {"language": language,
               "turns": [{"id": a, "speaker": t["speaker"], "text": t["text"]} for a, t in alias.items()]}
    result = provider.complete_json(
        system=CONSISTENCY_SYSTEM.format(language_name=SUPPORTED_NARRATION_LANGUAGES.get(language, language)),
        user=json.dumps(payload, ensure_ascii=False), schema=CONSISTENCY_SCHEMA, schema_name="consistency",
        task="consistency")

    alerts, seen = [], set()
    for a in result.data.get("alerts", []):
        ta, tb = alias.get(a.get("segment_a")), alias.get(a.get("segment_b"))
        qa, qb = str(a.get("quote_a", "")).strip(), str(a.get("quote_b", "")).strip()
        if not (ta and tb and qa and qb):
            continue
        if ta["speaker"] not in STATEMENT_SPEAKERS or tb["speaker"] not in STATEMENT_SPEAKERS:
            continue                                       # only her own statements are compared
        if not (fg.quote_in(qa, ta["text"]) and fg.quote_in(qb, tb["text"])):
            continue                                       # unverifiable -> discard (never invent)
        if fg._quote_tokens(qa) == fg._quote_tokens(qb):
            continue
        aid = alert_id(qa, qb)
        if aid in seen:
            continue
        seen.add(aid)
        kind = a.get("kind") if a.get("kind") in ("conflict", "self_correction", "other_person_differs") else "conflict"
        alerts.append({"id": aid, "segment_a": ta["id"], "quote_a": qa, "segment_b": tb["id"], "quote_b": qb,
                       "topic": a.get("topic", "other"), "kind": kind,
                       "explanation": str(a.get("explanation", "")).strip()[:300],
                       "severity": a.get("severity") if a.get("severity") in ("major", "minor") else "major",
                       "ask": str(a.get("ask", "") or "").strip()[:300], "status": "open"})
    info = {"provider": result.provider, "model": result.model, "latency_ms": result.latency_ms,
            "prompt_version": CONSISTENCY_PROMPT_VERSION}
    return alerts, info


def merge(new: list[dict], previous: list[dict]) -> list[dict]:
    """Keep the officer's decisions. Resolved alerts stay on record even if no longer detected."""
    prev = {a["id"]: a for a in previous}
    out = []
    for a in new:
        p = prev.get(a["id"])
        out.append({**a, "status": p["status"]} if p else a)
    new_ids = {a["id"] for a in new}
    out += [p for p in previous if p["id"] not in new_ids and p.get("status") != "open"]
    return out
