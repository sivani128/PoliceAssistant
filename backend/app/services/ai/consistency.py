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



def _norm_name(name: str) -> str:
    return " ".join(name.casefold().replace(".", " ").split())


def name_conflicts(people: list[dict], turns: list[dict], language: str = "en") -> list[dict]:
    """Rule-based backup: the same person (same relation to the complainant, e.g. "wife", or the victim) named
    differently in her own words -> an alert with both quotes. Works even when the AI check misses it or fails."""
    speaker_of = {t["id"]: t["speaker"] for t in turns}
    groups: dict[str, list[dict]] = {}
    for p in people:
        if not p.get("name") or speaker_of.get(p.get("segment_id"), "conversation") not in STATEMENT_SPEAKERS:
            continue
        rtype = p.get("relation_type") or "unknown"
        key = f"rel:{rtype}" if rtype not in ("unknown", "other", "") else (
            "victim" if p.get("role") == "victim" else None)
        if key:
            groups.setdefault(key, []).append(p)
    out = []
    for key, items in groups.items():
        first = items[0]
        for other in items[1:]:
            if _norm_name(other["name"]) == _norm_name(first["name"]) or _norm_name(other["name"]) in _norm_name(first["name"]) \
                    or _norm_name(first["name"]) in _norm_name(other["name"]):
                continue                                   # "Reshma" and "Reshma Khan" are the same name
            if not (first.get("segment_id") and other.get("segment_id")):
                continue
            label = first.get("relation_label") or first.get("relation_to_complainant") or "the same person"
            out.append({"id": alert_id(first["quote"], other["quote"]), "segment_a": first["segment_id"],
                        "quote_a": first["quote"], "segment_b": other["segment_id"], "quote_b": other["quote"],
                        "topic": "name", "kind": "conflict", "severity": "major",
                        "explanation": f"{label}: named “{first['name']}” and later “{other['name']}”.",
                        "ask": "", "status": "open"})
            break
    return out


def own_name_conflicts(details: list[dict], turns: list[dict]) -> list[dict]:
    """Her own name given two different ways (two verified "name" details with different values)."""
    names = [d for d in details if d.get("field") in ("name", "name_also") and d.get("segment_id")]
    for a in names:
        for b in names:
            if a is not b and _norm_name(a["value"]) != _norm_name(b["value"]) and \
                    _norm_name(a["value"]) not in _norm_name(b["value"]) and _norm_name(b["value"]) not in _norm_name(a["value"]):
                return [{"id": alert_id(a["quote"], b["quote"]), "segment_a": a["segment_id"], "quote_a": a["quote"],
                         "segment_b": b["segment_id"], "quote_b": b["quote"], "topic": "name", "kind": "conflict",
                         "severity": "major", "explanation": f"Her name was given as “{a['value']}” and as “{b['value']}”.",
                         "ask": "", "status": "open"}]
    return []
