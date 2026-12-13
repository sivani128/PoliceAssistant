"""Draft generation, follow-up incorporation and officer-edit processing. Framework-free for testability.

Turns are dicts {id, speaker, text}; `speaker` is "complainant" or "officer". For backward
compatibility, (id, text) tuples are accepted and treated as complainant turns.
"""
from __future__ import annotations

import json
import re

from app.services.ai import dates
from app.services.ai import fact_guard as fg
from app.services.ai.llm_base import LLMProvider
from app.services.ai.prompts import (DRAFT_PROMPT_VERSION, DRAFT_SCHEMA, DRAFT_SYSTEM, INCORPORATE_EXTRA)
from app.services.ai.prompts import OTHER_SPEAKER_KINDS, PERSON_ROLES, UNCLEAR_REASONS
from app.services.lexicon import (ESSENTIAL_KEYS, INCIDENT_CATEGORY_LABELS, RELATION_TYPES,
                                  SUPPORTED_NARRATION_LANGUAGES, UNKNOWN_KEYS)


# Turns whose words can be the complainant's statements: labelled complainant turns, and unlabelled
# "conversation" recordings (which may also contain questions; the AI separates them, and anything
# unclear goes to needs_confirmation instead of the statement).
STATEMENT_SPEAKERS = {"complainant", "conversation"}
RELATIONS = {"S/o", "D/o", "W/o", "C/o"}
TEXT_FIELDS = {"name", "relative_name", "age", "address", "phone", "victim_name", "victim_age"}
MAX_LIST = 30            # cap on people / other speakers / unclear parts kept from one AI answer


class DraftError(Exception):
    pass


def _norm_turns(turns) -> list[dict]:
    out = []
    for t in turns:
        if isinstance(t, dict):
            out.append({"id": t["id"], "speaker": t.get("speaker", "complainant"), "text": t["text"],
                        "said_at": t.get("said_at")})
        elif len(t) == 3:
            out.append({"id": t[0], "speaker": t[1], "text": t[2]})
        else:
            out.append({"id": t[0], "speaker": "complainant", "text": t[1]})
    return out


def _call(provider: LLMProvider, language: str, turns: list[dict], extra: str = "", extra_payload: dict | None = None,
          category: str | None = None, task: str = "draft"):
    alias_to_id = {f"S{i + 1}": t["id"] for i, t in enumerate(turns)}
    id_to_alias = {v: k for k, v in alias_to_id.items()}
    system = DRAFT_SYSTEM.format(language_name=SUPPORTED_NARRATION_LANGUAGES.get(language, language),
                                 keys=", ".join(UNKNOWN_KEYS), extra=extra,
                                 matter=INCIDENT_CATEGORY_LABELS.get(category or "", "not selected"),
                                 relations=", ".join(RELATION_TYPES))
    payload = {"language": language,
               "turns": [{"id": id_to_alias[t["id"]], "speaker": t["speaker"], "text": t["text"]} for t in turns]}
    if extra_payload:
        payload.update(extra_payload(id_to_alias) if callable(extra_payload) else extra_payload)
    result = provider.complete_json(system=system, user=json.dumps(payload, ensure_ascii=False), schema=DRAFT_SCHEMA,
                                    schema_name="complaint_draft", task=task)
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
        question = str(it.get("question", "") or "").strip()[:240] if status == "not_stated" else ""
        out.append({"key": key, "label": UNKNOWN_KEYS[key], "status": status, "quote": quote,
                    "segment_id": sid if sid in text_of else None, "verified": verified, "question": question})
    return out


import re as _re
_RELATION_WORDS = {"बीवी", "बीबी", "पत्नी", "पति", "बेटा", "बेटी", "भाई", "बहन", "माँ", "मां", "पिता", "पापा", "मम्मी", "बायको",
                   "नवरा", "मुलगा", "मुलगी", "आई", "बाबा", "wife", "husband", "son", "daughter", "brother", "sister",
                   "mother", "father", "mom", "dad", "my wife", "my son", "my daughter", "मेरी बीवी", "मेरी पत्नी", "मेरा बेटा"}


def _is_relation_word(value: str) -> bool:
    return value.strip().strip(".,!?।").lower() in _RELATION_WORDS


_AGE_WORDS = _re.compile(r"(साल|वर्ष|बरस|उम्र|उमर|वय|वर्षे|years?|yrs|age|বছর|বয়স|ਸਾਲ|ਉਮਰ|વર્ષ|ઉંમર|ବର୍ଷ|ବୟସ|வயது|ஆண்டு|సంవత్సరాలు|వయస్సు|"
                        r"ವರ್ಷ|ವಯಸ್ಸು|വയസ്സ്|വർഷം)", _re.I)


def verify_complainant_details(items: list[dict], alias_to_id: dict, turns: list[dict]) -> list[dict]:
    """Keep a detail only if her quoted words are in the transcript and the value comes from that quote."""
    text_of = {t["id"]: t["text"] for t in turns if t["speaker"] in STATEMENT_SPEAKERS}
    out, seen = [], set()
    for it in items:
        field, value, quote = it.get("field"), str(it.get("value", "")).strip(), str(it.get("quote", "")).strip()
        if field not in TEXT_FIELDS | {"relation", "filing_for", "victim_relation", "gender"}:
            continue
        if field in seen and field != "name":
            continue
        if field == "gender":
            value = {"male": "Male", "female": "Female", "m": "Male", "f": "Female"}.get(value.lower(), "")
            if not value:
                continue
        if field in ("name", "relative_name", "victim_name") and _is_relation_word(value):
            continue                       # "बीवी" / "wife" is a relation, not a person's name
        if not value or not quote:
            continue
        sid = alias_to_id.get(str(it.get("segment_id", "")))
        candidates = ([text_of[sid]] if sid in text_of else []) + list(text_of.values())
        if not any(fg.quote_in(quote, t) for t in candidates):
            continue
        if field == "relation":
            if value not in RELATIONS:
                continue
        elif field == "filing_for":
            if value not in ("self", "other"):
                continue
        elif field == "victim_relation":
            if value not in RELATION_TYPES or value == "unknown":
                continue
        exact = field in ("relation", "filing_for", "victim_relation", "gender") or fg.quote_in(value, quote) or (
            sid in text_of and fg.quote_in(value, text_of[sid]))
        # An age said in words ("बयालीस साल") cannot match the digits "42": accept it only when the quote is clearly
        # about age, and mark it for the officer to check. Any other value must be copied from her words.
        spoken_age = (field in ("age", "victim_age") and value.isdigit() and 0 < int(value) <= 120
                      and _AGE_WORDS.search(quote) is not None)
        if not (exact or spoken_age):
            continue
        if field in seen:                  # a second "name": kept only for the name-change check, never filled in
            out.append({"field": "name_also", "value": value, "quote": quote, "segment_id": sid if sid in text_of else None})
            continue
        seen.add(field)
        out.append({"field": field, "value": value, "quote": quote, "segment_id": sid if sid in text_of else None,
                    **({} if exact else {"check": True})})
    if "relation" in seen and "relative_name" not in seen:
        out = [d for d in out if d["field"] != "relation"]
    # gender from the stated relation (son of / daughter of / wife of), when the AI did not give it
    rel = next((d for d in out if d["field"] == "relation"), None)
    if rel and "gender" not in seen and rel["value"] in ("S/o", "D/o", "W/o"):
        out.append({"field": "gender", "value": "Male" if rel["value"] == "S/o" else "Female", "quote": rel["quote"],
                    "segment_id": rel["segment_id"], "check": True})
    # details about another person mean the complaint is on their behalf, even if "filing_for" was not given
    if {"victim_name", "victim_relation"} & seen and "filing_for" not in seen:
        src = next(d for d in out if d["field"] in ("victim_name", "victim_relation"))
        out.append({"field": "filing_for", "value": "other", "quote": src["quote"], "segment_id": src["segment_id"]})
    if any(d["field"] == "filing_for" and d["value"] == "self" for d in out):
        out = [d for d in out if d["field"] not in ("victim_name", "victim_relation", "victim_age")]
    return out


def _short_id(prefix: str, *parts) -> str:
    import hashlib
    return prefix + hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:10]


def _verified_quote(quote: str, sid: str | None, text_of: dict) -> bool:
    candidates = ([text_of[sid]] if sid in text_of else []) + list(text_of.values())
    return bool(quote) and any(fg.quote_in(quote, t) for t in candidates)


def verify_people(items: list[dict], alias_to_id: dict, turns: list[dict]) -> list[dict]:
    """People involved, with their role and relation to the complainant. Kept only with a real quote."""
    text_of = {t["id"]: t["text"] for t in turns}
    out, seen = [], set()
    for it in items[:MAX_LIST]:
        quote = str(it.get("quote", "")).strip()
        sid = alias_to_id.get(str(it.get("segment_id", "")))
        if not _verified_quote(quote, sid, text_of):
            continue
        name = str(it.get("name", "")).strip()[:120]
        if name and not fg.quote_in(name, quote) and not any(fg.quote_in(name, t) for t in text_of.values()):
            name = ""                                    # a name must be one that was said
        role = it.get("role") if it.get("role") in PERSON_ROLES else "other"
        rtype = it.get("relation_type") if it.get("relation_type") in RELATION_TYPES else "unknown"
        key = (name.casefold(), role, quote.casefold())
        if key in seen:
            continue
        seen.add(key)
        out.append({"name": name, "role": role, "relation_to_complainant": str(it.get("relation_to_complainant", "")).strip()[:120],
                    "relation_type": rtype, "relation_label": RELATION_TYPES[rtype],
                    "description": str(it.get("description", "")).strip()[:300], "quote": quote,
                    "segment_id": sid if sid in text_of else None})
    return out


def verify_other_speakers(items: list[dict], alias_to_id: dict, turns: list[dict]) -> list[dict]:
    """Words said by someone other than the complainant. Kept out of the statement; shown for the officer."""
    text_of = {t["id"]: t["text"] for t in turns}
    out = []
    for it in items[:MAX_LIST]:
        quote = str(it.get("quote", "")).strip()
        sid = alias_to_id.get(str(it.get("segment_id", "")))
        if not _verified_quote(quote, sid, text_of):
            continue
        sid_ok = sid if sid in text_of else None
        out.append({"id": _short_id("o", quote, sid_ok),
                    "who": it.get("who") if it.get("who") in OTHER_SPEAKER_KINDS else "unknown",
                    "relation": str(it.get("relation", "")).strip()[:120],
                    "summary": str(it.get("summary", "")).strip()[:300], "quote": quote,
                    "segment_id": sid if sid in text_of else None, "adds_new_fact": bool(it.get("adds_new_fact")),
                    "status": "open"})
    return out


def verify_unclear(items: list[dict], alias_to_id: dict, turns: list[dict]) -> list[dict]:
    text_of = {t["id"]: t["text"] for t in turns}
    out = []
    for it in items[:MAX_LIST]:
        quote = str(it.get("quote", "")).strip()
        sid = alias_to_id.get(str(it.get("segment_id", "")))
        if not _verified_quote(quote, sid, text_of):
            continue
        out.append({"quote": quote, "segment_id": sid if sid in text_of else None,
                    "reason": it.get("reason") if it.get("reason") in UNCLEAR_REASONS else "unclear_words"})
    return out


def incident_date(checklist: list[dict], when: dict | None, alias_to_id: dict, turns: list[dict]) -> dict | None:
    """Calendar date of the incident, calculated by code from the complainant's own words and the day they were
    recorded. Uses the verified DATE quote first, then the AI's reading of "when" (its quote must be in the
    transcript). None when nothing date-like was said."""
    said_at = {t["id"]: t.get("said_at") for t in turns}
    text_of = {t["id"]: t["text"] for t in turns if t["speaker"] in STATEMENT_SPEAKERS}
    date_item = next((c for c in checklist if c["key"] == "DATE" and c["status"] == "stated" and c["verified"]), None)
    if date_item:
        sid = date_item.get("segment_id")
        r = dates.resolve(date_item["quote"], said_at.get(sid), when if isinstance(when, dict) else None)
        if r:
            return {**r, "segment_id": sid}
    if isinstance(when, dict) and when.get("relative") not in (None, "none", "other"):
        quote = str(when.get("quote", "")).strip()
        sid = alias_to_id.get(str(when.get("segment_id", "")))
        if quote and _verified_quote(quote, sid, text_of):
            r = dates.resolve(quote, said_at.get(sid), when)
            if r:
                return {**r, "segment_id": sid}
    return None


def add_date_to_blocks(blocks: list[dict], info: dict | None, only_ids: set[str] | None = None) -> list[dict]:
    """Write the calculated date next to the complainant's words, in the first paragraph that has them.
    Paragraphs citing the turn with those words are tried first."""
    if not info or any(info["display"] in b.get("text", "") for b in blocks):
        return blocks
    order = sorted(range(len(blocks)), key=lambda i: info.get("segment_id") not in blocks[i].get("source_segment_ids", []))
    for i in order:
        b = blocks[i]
        if only_ids is not None and b["id"] not in only_ids:
            continue
        new = dates.insert_into_text(b["text"], info)
        if new:
            blocks = list(blocks)
            blocks[i] = {**b, "text": new}
            break
    return blocks


def _date_tags(content: dict) -> list[str]:
    info = content.get("incident_date")
    if not info:
        return []
    return [f" (~{info['display']})", f" ({info['display']})"]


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


def missing_from_checklist(checklist: list[dict], previous_missing: list[dict] | None = None,
                           category: str | None = None) -> list[dict]:
    """Missing details, essential ones first (by type of matter), each with a question the officer can ask."""
    prev = {m["key"]: m for m in (previous_missing or [])}
    essential = ESSENTIAL_KEYS.get(category or "", ESSENTIAL_KEYS[""])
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
                        "status": p["status"] if p else "open", "has_placeholder": False,
                        "question": it.get("question", ""),
                        "importance": "essential" if it["key"] in essential else "useful"})
    missing.sort(key=lambda m: (m["importance"] != "essential",
                                essential.index(m["key"]) if m["key"] in essential else 99))
    return missing


def _extras(data: dict, alias_to_id: dict, turns: list[dict], checklist: list[dict]) -> dict:
    """People, other voices, unclear parts and the calculated incident date, all checked against the transcript."""
    def lst(k):
        v = data.get(k)
        return v if isinstance(v, list) else []
    return {"people": verify_people([x for x in lst("people") if isinstance(x, dict)], alias_to_id, turns),
            "other_speakers": verify_other_speakers([x for x in lst("other_speakers") if isinstance(x, dict)],
                                                    alias_to_id, turns),
            "unclear_parts": verify_unclear([x for x in lst("unclear_parts") if isinstance(x, dict)], alias_to_id, turns),
            "incident_date": incident_date(checklist, data.get("when"), alias_to_id, turns)}


def generate_draft(provider: LLMProvider, language: str, turns, category: str | None = None) -> tuple[dict, dict]:
    turns = _norm_turns(turns)
    if not any(t["speaker"] in STATEMENT_SPEAKERS and t["text"].strip() for t in turns):
        raise DraftError("No narration from the complainant to draft from.")
    result, alias_to_id = _call(provider, language, turns, category=category)
    if not _parse_blocks(result.data, alias_to_id, "b"):
        # never accept an empty statement when there is speech: one more careful attempt
        result, alias_to_id = _call(provider, language, turns, category=category, task="draft_retry", extra=(
            "\nIMPORTANT: a previous attempt returned no paragraphs. The turns DO contain the complainant's account, "
            "mixed with the officer's questions (and possibly in mixed scripts, e.g. Hindi written in Urdu script or "
            "English letters). Write the complainant's account as the first-person statement."))
        if not _parse_blocks(result.data, alias_to_id, "b"):
            raise DraftError("The AI returned an empty statement. Press Re-create statement to try again.")
    data = result.data
    checklist = verify_checklist(data.get("checklist", []), alias_to_id, turns)
    extras = _extras(data, alias_to_id, turns, checklist)
    omitted = [{"segment_id": alias_to_id[o["segment_id"]], "reason": o["reason"]}
               for o in data.get("omitted_segments", []) if o.get("segment_id") in alias_to_id]
    content = {"blocks": add_date_to_blocks(_parse_blocks(data, alias_to_id, "b"), extras["incident_date"]),
               "checklist": checklist, **extras, "category": category or "",
               "missing_fields": missing_from_checklist(checklist, category=category), "omitted_segments": omitted,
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
                as_addition: bool = False, category: str | None = None) -> tuple[dict, dict]:
    """Add paragraphs for follow-up answers without touching existing paragraphs.

    as_addition=True: the new paragraphs are a *proposal* ("addition": True) shown to the officer under
    "To be added to the statement"; they join the statement only when the officer submits them.
    """
    turns = _norm_turns(turns)
    new_ids = new_turn_ids(content, turns)
    if not new_ids:
        raise DraftError("There are no new questions or answers to add.")
    existing = [b["text"] for b in content.get("blocks", []) if b.get("status") != "removed"]
    category = category if category is not None else content.get("category")
    result, alias_to_id = _call(provider, language, turns, INCORPORATE_EXTRA,
                                lambda id_to_alias: {"existing_paragraphs": existing,
                                                     "new_turn_ids": [id_to_alias[i] for i in new_ids]},
                                category=category)
    data = result.data
    new_blocks = [b for b in _parse_blocks(data, alias_to_id, f"n{version}_")
                  if set(b["source_segment_ids"]) & set(new_ids)]
    for b in new_blocks:
        b["addition"] = as_addition
    # everything heard in this addition is accounted for: cited by a proposed paragraph or omitted (questions)
    cited_new = {i for b in new_blocks for i in b["source_segment_ids"]}
    checklist = verify_checklist(data.get("checklist", []), alias_to_id, turns) or content.get("checklist", [])
    extras = _extras(data, alias_to_id, turns, checklist)
    # keep what was found earlier when the update finds nothing new (the whole conversation is re-read)
    for k in ("people", "other_speakers", "unclear_parts"):
        if not extras[k]:
            extras[k] = content.get(k, [])
    prev_other = {o.get("id"): o.get("status", "open") for o in content.get("other_speakers", [])}
    for o in extras["other_speakers"]:
        o["status"] = prev_other.get(o.get("id"), o.get("status", "open"))
    extras["incident_date"] = extras["incident_date"] or content.get("incident_date")
    new_blocks = add_date_to_blocks(content.get("blocks", []) + new_blocks, extras["incident_date"],
                                    only_ids={b["id"] for b in new_blocks})[len(content.get("blocks", [])):]
    omitted = content.get("omitted_segments", []) + [
        {"segment_id": alias_to_id[o["segment_id"]], "reason": o["reason"]}
        for o in data.get("omitted_segments", [])
        if o.get("segment_id") in alias_to_id and alias_to_id[o["segment_id"]] in new_ids]
    omitted_ids = {o["segment_id"] for o in omitted}
    omitted += [{"segment_id": i, "reason": "officer_question"} for i in new_ids
                if i not in cited_new and i not in omitted_ids]
    officer_missing = [m for m in content.get("missing_fields", []) if m.get("source") != "placeholder"]
    updated = {**content, "blocks": content.get("blocks", []) + new_blocks, "checklist": checklist, **extras,
               "category": category or "",
               "missing_fields": missing_from_checklist(checklist, officer_missing, category), "omitted_segments": omitted,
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
    tags = _date_tags(content)
    blocks, draft_flags = fg.check_draft(content.get("blocks", []), segments, tags)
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
        info = content.get("incident_date")
        if info and info["display"] in b["text"]:
            b["flags"].append(fg.Flag("DATE_CALCULATED", fg.WARNING,
                                      f"The date {info['display']} ({info['weekday']}) was calculated by the app from "
                                      f"{info['basis']}. Confirm it with the complainant."
                                      + (" It is approximate." if info.get("approximate") else ""),
                                      info["display"]).to_dict())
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
                        turns, alert_statuses: dict[str, str] | None = None,
                        speaker_statuses: dict[str, str] | None = None) -> dict:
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

    others = []
    for o in previous.get("other_speakers", []):
        st = (speaker_statuses or {}).get(o.get("id"), o.get("status", "open"))
        others.append({**o, "status": st if st in {"open", "confirmed", "ignored"} else "open"})

    # once no proposed addition is left (submitted or discarded), the pending addition is closed
    pending = previous.get("pending_addition_turns", []) if any(b["addition"] for b in blocks) else []
    return recheck({**previous, "blocks": blocks, "missing_fields": missing, "consistency_alerts": alerts,
                    "other_speakers": others, "pending_addition_turns": pending}, turns)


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
        # "useful" details (not essential for this type of matter) are shown, but do not hold up read-back
        if m.get("status") == "open" and m.get("importance", "essential") == "essential":
            problems.append(f"Missing information not addressed: {m.get('label', m['key'])}.")
    for a in content.get("consistency_alerts", []):
        if a.get("status", "open") == "open":
            problems.append(f"Statements differ ({a.get('topic', 'other')}): clarify with the complainant.")
    n_other = sum(1 for o in content.get("other_speakers", []) if o.get("adds_new_fact") and o.get("status", "open") == "open")
    if n_other:
        problems.append(f"Another person said {n_other} thing(s) the complainant did not: confirm with the complainant "
                        "or mark them as not used.")
    return problems


def compose_final_text(content: dict) -> str:
    return "\n\n".join(b["text"] for b in content.get("blocks", [])
                       if b.get("status") != "removed" and not b.get("addition"))



def extract_details(provider: LLMProvider, turns: list[dict]) -> list[dict]:
    """Basic-details step: the complainant's own details from the conversation so far, each with a verified quote."""
    from app.services.ai.prompts import DETAILS_SCHEMA, DETAILS_SYSTEM
    from app.services.lexicon import RELATION_TYPES as _REL
    turns = [t for t in _norm_turns(turns) if t["text"].strip()]
    if not turns:
        return []
    alias_to_id = {f"S{i + 1}": t["id"] for i, t in enumerate(turns)}
    payload = {"turns": [{"id": f"S{i + 1}", "speaker": t["speaker"], "text": t["text"]} for i, t in enumerate(turns)]}
    r = provider.complete_json(system=DETAILS_SYSTEM.format(relations=", ".join(_REL)),
                               user=json.dumps(payload, ensure_ascii=False), schema=DETAILS_SCHEMA,
                               schema_name="complainant_details", task="details")
    return verify_complainant_details(r.data.get("complainant_details", []), alias_to_id, turns)



# ---- details without AI (AI busy): only very plain phrases, each kept with the words it came from
_NAME_RX = [re.compile(r"(?:my name is|name is)\s+([A-Za-z][A-Za-z.]+(?:\s+[A-Za-z][A-Za-z.]+){0,2})", re.I),
            re.compile(r"(?:मेरा नाम|मेरा नांव|माझे नाव|माझं नाव|नाम)\s+([\u0900-\u097F]+(?:\s+[\u0900-\u097F]+){0,2}?)\s*(?:है|हैं|आहे|।|,|$)")]
_AGE_RX = [re.compile(r"(\d{1,3})\s*(?:years?|yrs?|साल|वर्ष|वर्षे|बरस)", re.I),
           re.compile(r"(?:age|उम्र|उमर|वय)\D{0,12}(\d{1,3})", re.I)]
_PHONE_RX = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?([6-9](?:[\s-]?\d){9})(?!\d)")


def details_by_rules(turns: list[dict]) -> list[dict]:
    out: dict[str, dict] = {}
    for t in turns:
        if t.get("speaker") == "officer":
            continue
        text = t.get("text", "")
        for rx in _NAME_RX:
            m = rx.search(text)
            words = m.group(1).split() if m else []
            while words and words[-1].lower() in {"and", "from", "i", "my", "age", "aged", "sir", "madam", "ji"}:
                words.pop()
            if words and "name" not in out and not _is_relation_word(" ".join(words)):
                out["name"] = {"field": "name", "value": " ".join(words), "quote": m.group(0).strip(), "segment_id": t.get("id")}
        for rx in _AGE_RX:
            m = rx.search(text)
            if m and "age" not in out and 0 < int(m.group(1)) <= 120:
                out["age"] = {"field": "age", "value": m.group(1), "quote": m.group(0).strip(), "segment_id": t.get("id")}
        m = _PHONE_RX.search(text)
        if m and "phone" not in out:
            out["phone"] = {"field": "phone", "value": re.sub(r"\D", "", m.group(1)), "quote": m.group(0).strip(), "segment_id": t.get("id")}
    return list(out.values())
