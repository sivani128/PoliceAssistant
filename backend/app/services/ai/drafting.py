"""Draft generation, follow-up incorporation and officer-edit processing. Framework-free for testability.

Turns are dicts {id, speaker, text}; `speaker` is "complainant" or "officer". For backward
compatibility, (id, text) tuples are accepted and treated as complainant turns.
"""
from __future__ import annotations

import json

from app.services.ai import fact_guard as fg
from app.services.ai.llm_base import LLMProvider
from app.services.ai.prompts import (DRAFT_PROMPT_VERSION, DRAFT_SCHEMA, DRAFT_SYSTEM, INCORPORATE_EXTRA)
from app.services.lexicon import SUPPORTED_NARRATION_LANGUAGES, UNKNOWN_KEYS


# Turns whose words can be the complainant's statements: labelled complainant turns, and unlabelled
# "conversation" recordings (which may also contain questions; the AI separates them, and anything
# unclear goes to needs_confirmation instead of the statement).
STATEMENT_SPEAKERS = {"complainant", "conversation"}
RELATIONS = {"S/o", "D/o", "W/o", "C/o"}


class DraftError(Exception):
    pass


def _norm_turns(turns) -> list[dict]:
    out = []
    for t in turns:
        if isinstance(t, dict):
            out.append({"id": t["id"], "speaker": t.get("speaker", "complainant"), "text": t["text"]})
        elif len(t) == 3:
            out.append({"id": t[0], "speaker": t[1], "text": t[2]})
        else:
            out.append({"id": t[0], "speaker": "complainant", "text": t[1]})
    return out


def _call(provider: LLMProvider, language: str, turns: list[dict], extra: str = "", extra_payload: dict | None = None):
    alias_to_id = {f"S{i + 1}": t["id"] for i, t in enumerate(turns)}
    id_to_alias = {v: k for k, v in alias_to_id.items()}
    system = DRAFT_SYSTEM.format(language_name=SUPPORTED_NARRATION_LANGUAGES.get(language, language),
                                 keys=", ".join(UNKNOWN_KEYS), extra=extra)
    payload = {"language": language,
               "turns": [{"id": id_to_alias[t["id"]], "speaker": t["speaker"], "text": t["text"]} for t in turns]}
    if extra_payload:
        payload.update(extra_payload(id_to_alias) if callable(extra_payload) else extra_payload)
    result = provider.complete_json(system=system, user=json.dumps(payload, ensure_ascii=False), schema=DRAFT_SCHEMA,
                                    schema_name="complaint_draft", task="draft")
    if not isinstance(result.data.get("blocks"), list):
        raise DraftError("AI returned an invalid draft structure.")
    return result, alias_to_id


def _parse_blocks(data: dict, alias_to_id: dict, prefix: str) -> list[dict]:
    blocks = []
    for i, b in enumerate(data.get("blocks", [])):
        text = str(b.get("text", "")).strip()
        if not text:
            continue
        ids = [alias_to_id[a] for a in b.get("source_segment_ids", []) if a in alias_to_id]
        blocks.append({"id": f"{prefix}{i + 1}", "text": text, "source_segment_ids": ids, "origin": "ai",
                       "status": "pending", "flags": []})
    return blocks


def verify_checklist(items: list[dict], alias_to_id: dict, turns: list[dict]) -> list[dict]:
    """Accept 'stated' / 'does not know' only when the quoted words are really in the complainant's turns."""
    text_of = {t["id"]: t["text"] for t in turns if t["speaker"] in STATEMENT_SPEAKERS}
    out, seen = [], set()
    for it in items:
        key = it.get("key")
        if key not in UNKNOWN_KEYS or key in seen:
            continue
        seen.add(key)
        status = it.get("status") if it.get("status") in {"stated", "complainant_does_not_know", "not_stated",
                                                          "not_applicable"} else "not_stated"
        quote = str(it.get("quote", "")).strip()
        sid = alias_to_id.get(str(it.get("segment_id", "")))
        verified = False
        if status in ("stated", "complainant_does_not_know") and quote:
            first = [text_of[sid]] if sid in text_of else []
            verified = any(fg.quote_in(quote, t) for t in first + list(text_of.values()))
        out.append({"key": key, "label": UNKNOWN_KEYS[key], "status": status, "quote": quote,
                    "segment_id": sid if sid in text_of else None, "verified": verified})
    return out


def verify_complainant_details(items: list[dict], alias_to_id: dict, turns: list[dict]) -> list[dict]:
    """Keep a detail only if her quoted words are in the transcript and the value comes from that quote."""
    text_of = {t["id"]: t["text"] for t in turns if t["speaker"] in STATEMENT_SPEAKERS}
    out, seen = [], set()
    for it in items:
        field, value, quote = it.get("field"), str(it.get("value", "")).strip(), str(it.get("quote", "")).strip()
        if field not in {"name", "relation", "relative_name", "age", "address", "phone"} or field in seen:
            continue
        if not value or not quote:
            continue
        sid = alias_to_id.get(str(it.get("segment_id", "")))
        candidates = ([text_of[sid]] if sid in text_of else []) + list(text_of.values())
        if not any(fg.quote_in(quote, t) for t in candidates):
            continue
        if field == "relation":
            if value not in RELATIONS:
                continue
        elif not (fg.quote_in(value, quote) or (sid in text_of and fg.quote_in(value, text_of[sid]))):
            continue                       # value must be copied from the complainant's words, not inferred
        seen.add(field)
        out.append({"field": field, "value": value, "quote": quote, "segment_id": sid if sid in text_of else None})
    if "relation" in seen and "relative_name" not in seen:
        out = [d for d in out if d["field"] != "relation"]
    return out


def verify_needs_confirmation(items: list[dict], alias_to_id: dict, turns: list[dict]) -> list[dict]:
    text_of = {t["id"]: t["text"] for t in turns}
    out = []
    for it in items:
        detail, quote = str(it.get("detail", "")).strip(), str(it.get("quote", "")).strip()
        sid = alias_to_id.get(str(it.get("segment_id", "")))
        if not detail:
            continue
        if quote and not any(fg.quote_in(quote, t) for t in ([text_of[sid]] if sid in text_of else []) + list(text_of.values())):
            quote = ""
        out.append({"detail": detail, "quote": quote, "segment_id": sid if sid in text_of else None})
    return out


def missing_from_checklist(checklist: list[dict], previous_missing: list[dict] | None = None) -> list[dict]:
    prev = {m["key"]: m for m in (previous_missing or [])}
    missing = []
    for it in checklist:
        needs = it["status"] == "not_stated" or (it["status"] in ("stated", "complainant_does_not_know")
                                                 and not it["verified"])
        if not needs:
            continue
        if it["status"] == "not_stated":
            note = "Not mentioned yet. Ask the complainant."
        else:
            note = (f"The AI reported this as said ('{it['quote']}'), but those words are not in the transcript. "
                    "Please check." if it["quote"] else "The AI could not quote the complainant for this. Please check.")
        p = prev.get(it["key"])
        missing.append({"key": it["key"], "label": it["label"], "note": note, "source": "ai",
                        "status": p["status"] if p else "open", "has_placeholder": False})
    return missing


def generate_draft(provider: LLMProvider, language: str, turns) -> tuple[dict, dict]:
    turns = _norm_turns(turns)
    if not any(t["speaker"] in STATEMENT_SPEAKERS and t["text"].strip() for t in turns):
        raise DraftError("No narration from the complainant to draft from.")
    result, alias_to_id = _call(provider, language, turns)
    data = result.data
    checklist = verify_checklist(data.get("checklist", []), alias_to_id, turns)
    omitted = [{"segment_id": alias_to_id[o["segment_id"]], "reason": o["reason"]}
               for o in data.get("omitted_segments", []) if o.get("segment_id") in alias_to_id]
    content = {"blocks": _parse_blocks(data, alias_to_id, "b"), "checklist": checklist,
               "missing_fields": missing_from_checklist(checklist), "omitted_segments": omitted,
               "consistency_alerts": [], "prompt_version": DRAFT_PROMPT_VERSION,
               "complainant_suggestions": verify_complainant_details(data.get("complainant_details", []), alias_to_id, turns),
               "needs_confirmation": verify_needs_confirmation(data.get("needs_confirmation", []), alias_to_id, turns)}
    content = recheck(content, turns)
    info = {"provider": result.provider, "model": result.model, "latency_ms": result.latency_ms,
            "prompt_version": DRAFT_PROMPT_VERSION}
    return content, info


def new_turn_ids(content: dict, turns: list[dict]) -> list[str]:
    """Turns not yet represented in the draft (not cited by any block and not marked omitted)."""
    used = {i for b in content.get("blocks", []) for i in b.get("source_segment_ids", [])}
    used |= {o["segment_id"] for o in content.get("omitted_segments", [])}
    return [t["id"] for t in _norm_turns(turns) if t["id"] not in used]


def incorporate(provider: LLMProvider, language: str, turns, content: dict, version: int,
                as_addition: bool = False) -> tuple[dict, dict]:
    """Add paragraphs for follow-up answers without touching existing paragraphs.

    as_addition=True: the new paragraphs are a *proposal* ("addition": True) shown to the officer under
    "To be added to the statement"; they join the statement only when the officer submits them.
    """
    turns = _norm_turns(turns)
    new_ids = new_turn_ids(content, turns)
    if not new_ids:
        raise DraftError("There are no new questions or answers to add.")
    existing = [b["text"] for b in content.get("blocks", []) if b.get("status") != "removed"]
    result, alias_to_id = _call(provider, language, turns, INCORPORATE_EXTRA,
                                lambda id_to_alias: {"existing_paragraphs": existing,
                                                     "new_turn_ids": [id_to_alias[i] for i in new_ids]})
    data = result.data
    new_blocks = [b for b in _parse_blocks(data, alias_to_id, f"n{version}_")
                  if set(b["source_segment_ids"]) & set(new_ids)]
    for b in new_blocks:
        b["addition"] = as_addition
    # everything heard in this addition is accounted for: cited by a proposed paragraph or omitted (questions)
    cited_new = {i for b in new_blocks for i in b["source_segment_ids"]}
    checklist = verify_checklist(data.get("checklist", []), alias_to_id, turns) or content.get("checklist", [])
    omitted = content.get("omitted_segments", []) + [
        {"segment_id": alias_to_id[o["segment_id"]], "reason": o["reason"]}
        for o in data.get("omitted_segments", [])
        if o.get("segment_id") in alias_to_id and alias_to_id[o["segment_id"]] in new_ids]
    omitted_ids = {o["segment_id"] for o in omitted}
    omitted += [{"segment_id": i, "reason": "officer_question"} for i in new_ids
                if i not in cited_new and i not in omitted_ids]
    officer_missing = [m for m in content.get("missing_fields", []) if m.get("source") != "placeholder"]
    updated = {**content, "blocks": content.get("blocks", []) + new_blocks, "checklist": checklist,
               "missing_fields": missing_from_checklist(checklist, officer_missing), "omitted_segments": omitted,
               "complainant_suggestions": verify_complainant_details(data.get("complainant_details", []), alias_to_id, turns)
               or content.get("complainant_suggestions", []),
               "needs_confirmation": verify_needs_confirmation(data.get("needs_confirmation", []), alias_to_id, turns),
               "pending_addition_turns": (content.get("pending_addition_turns", []) + new_ids) if as_addition
               else content.get("pending_addition_turns", [])}
    updated = recheck(updated, turns)
    info = {"provider": result.provider, "model": result.model, "latency_ms": result.latency_ms,
            "prompt_version": DRAFT_PROMPT_VERSION, "incorporated_turns": len(new_ids)}
    return updated, info


def recheck(content: dict, turns) -> dict:
    """Re-run Fact Guard, extra checks, and rebuild the missing-information list. Called on every save."""
    turns = _norm_turns(turns)
    segments = {t["id"]: t["text"] for t in turns}
    speakers = {t["id"]: t["speaker"] for t in turns}
    blocks, draft_flags = fg.check_draft(content.get("blocks", []), segments)
    omitted = {o["segment_id"]: o["reason"] for o in content.get("omitted_segments", [])}
    kept_flags = []
    for f in draft_flags:
        if f["code"] == "UNCITED_SEGMENT":
            if speakers.get(f["evidence"]) == "officer" or omitted.get(f["evidence"]) == "officer_question":
                continue                                   # questions are not facts; not citing them is fine
            if f["evidence"] in omitted:
                f["message"] += f" (AI marked it as: {omitted[f['evidence']].replace('_', ' ')})"
        kept_flags.append(f)

    stated = {c["key"]: c for c in content.get("checklist", []) if c["status"] == "stated" and c.get("verified")}
    for b in blocks:
        for key in sorted(set(fg.find_placeholders(b["text"]))):
            if key in stated:
                b["flags"].append(fg.Flag("PLACEHOLDER_BUT_STATED", fg.WARNING,
                                          f"The complainant said '{stated[key]['quote']}' for this. Replace the "
                                          "placeholder with her words if that is what she meant.", key).to_dict())
        if b.get("origin") == "ai" and any(speakers.get(i) == "officer" for i in b["source_segment_ids"]):
            b["flags"].append(fg.Flag("FROM_OFFICER_QUESTION", fg.WARNING,
                                      "Part of this paragraph comes from an officer's question that the complainant "
                                      "confirmed. Make sure the question did not suggest the answer.").to_dict())

    placeholder_keys = {k for b in blocks if b.get("status") != "removed" for k in fg.find_placeholders(b["text"])}
    missing: list[dict] = []
    seen = set()
    for m in content.get("missing_fields", []):
        key = m["key"]
        seen.add(key)
        m = dict(m)
        if key in placeholder_keys:
            m["status"] = "open"
            m["has_placeholder"] = True
        else:
            if m.get("status") == "open" and (m.get("has_placeholder") or m.get("source") == "placeholder"):
                m["status"] = "resolved"
            m["has_placeholder"] = False
        missing.append(m)
    for key in sorted(placeholder_keys - seen):
        missing.append({"key": key, "label": UNKNOWN_KEYS.get(key, key), "note": "Placeholder in draft",
                        "source": "placeholder", "status": "open", "has_placeholder": True})
    return {**content, "blocks": blocks, "draft_flags": kept_flags, "missing_fields": missing}


def apply_officer_edits(previous: dict, submitted_blocks: list[dict], submitted_missing: list[dict],
                        turns, alert_statuses: dict[str, str] | None = None) -> dict:
    """Merge an officer's save into a new draft content.

    * changed text on an AI block -> origin becomes "officer_edited"
    * new blocks -> origin "officer"
    * acknowledgements carried by flag (code, evidence)
    * missing-field and consistency-alert statuses taken from the officer
    """
    prev_by_id = {b["id"]: b for b in previous.get("blocks", [])}
    blocks = []
    for sb in submitted_blocks:
        pb = prev_by_id.get(sb.get("id"))
        text = str(sb.get("text", "")).strip()
        if pb is None:
            origin = "officer"
        elif text != pb["text"] and pb["origin"] == "ai":
            origin = "officer_edited"
        else:
            origin = pb["origin"]
        status = sb.get("status", "pending")
        if status not in {"pending", "approved", "removed"}:
            status = "pending"
        blocks.append({"id": sb.get("id") or f"o{len(blocks) + 1}", "text": text,
                       "source_segment_ids": sb.get("source_segment_ids", pb["source_segment_ids"] if pb else []),
                       "origin": origin, "status": status, "flags": sb.get("flags", []),
                       "addition": bool(sb.get("addition", False))})

    officer_status = {m["key"]: m.get("status") for m in submitted_missing}
    missing = []
    for m in previous.get("missing_fields", []):
        st = officer_status.get(m["key"], m.get("status"))
        missing.append({**m, "status": st if st in {"open", "resolved", "not_applicable"} else "open"})

    alerts = []
    for a in previous.get("consistency_alerts", []):
        st = (alert_statuses or {}).get(a["id"], a.get("status", "open"))
        alerts.append({**a, "status": st if st in {"open", "clarified", "not_an_issue"} else "open"})

    # once no proposed addition is left (submitted or discarded), the pending addition is closed
    pending = previous.get("pending_addition_turns", []) if any(b["addition"] for b in blocks) else []
    return recheck({**previous, "blocks": blocks, "missing_fields": missing, "consistency_alerts": alerts,
                    "pending_addition_turns": pending}, turns)


def readiness(content: dict) -> list[str]:
    """Human-readable reasons the draft cannot go to read-back. Empty list = ready."""
    problems = []
    if any(b.get("addition") for b in content.get("blocks", [])) or content.get("pending_addition_turns"):
        problems.append("Additional details are waiting: submit them to the statement or discard them.")
    active = [b for b in content.get("blocks", []) if b.get("status") != "removed" and not b.get("addition")]
    if not active:
        problems.append("The draft has no paragraphs.")
    for i, b in enumerate(active, 1):
        if b.get("status") != "approved":
            problems.append(f"Paragraph {i} is not approved.")
        if fg.find_placeholders(b.get("text", "")):
            problems.append(f"Paragraph {i} still contains UNKNOWN placeholders.")
        unacked = [f["code"] for f in b.get("flags", []) if f["severity"] == fg.BLOCKING and not f.get("acknowledged")
                   and f["code"] != "UNKNOWN_PLACEHOLDER"]
        if unacked:
            problems.append(f"Paragraph {i} has unresolved checks: {', '.join(sorted(set(unacked)))}.")
    for m in content.get("missing_fields", []):
        if m.get("status") == "open":
            problems.append(f"Missing information not addressed: {m.get('label', m['key'])}.")
    for a in content.get("consistency_alerts", []):
        if a.get("status", "open") == "open":
            problems.append(f"Statements differ ({a.get('topic', 'other')}): clarify with the complainant.")
    return problems


def compose_final_text(content: dict) -> str:
    return "\n\n".join(b["text"] for b in content.get("blocks", [])
                       if b.get("status") != "removed" and not b.get("addition"))
