from __future__ import annotations

import json
import re

from app.services.ai import fact_guard as fg
from app.services.ai.llm_base import LLMProvider
from app.services.ai.prompts import (TRANSLATE_PROMPT_VERSION, TRANSLATE_SCHEMA, TRANSLATE_SYSTEM,
                                    TRANSLATE_TURNS_PROMPT_VERSION, TRANSLATE_TURNS_SCHEMA, TRANSLATE_TURNS_SYSTEM)
from app.services.lexicon import SUPPORTED_NARRATION_LANGUAGES


def translate(provider: LLMProvider, source_text: str, source_lang: str, target_lang: str) -> tuple[str, list[dict], dict]:
    names = SUPPORTED_NARRATION_LANGUAGES
    system = TRANSLATE_SYSTEM.format(source_name=names.get(source_lang, "the language(s) spoken"),
                                     target_name=names.get(target_lang, target_lang))
    user = json.dumps({"source_language": source_lang, "target_language": target_lang, "text": source_text},
                      ensure_ascii=False)
    result = provider.complete_json(system=system, user=user, schema=TRANSLATE_SCHEMA,
                                    schema_name="complaint_translation", task="translate")
    text = str(result.data.get("translation", "")).strip()
    flags = [f.to_dict() for f in fg.check_translation(source_text, text)]
    info = {"provider": result.provider, "model": result.model, "latency_ms": result.latency_ms,
            "prompt_version": TRANSLATE_PROMPT_VERSION}
    return text, flags, info


def recheck_translation(source_text: str, text: str) -> list[dict]:
    return [f.to_dict() for f in fg.check_translation(source_text, text)]


def _is_english(text: str) -> bool:
    """English copy check: almost all letters are Latin (a few names in other scripts are tolerated)."""
    letters = [ch for ch in text if ch.isalpha()]
    latin = sum(1 for ch in letters if ch.isascii())
    return not letters or latin / len(letters) >= 0.9


_SENTENCE_END = re.compile(r"(?<=[।॥.!?\n])\s+")
PIECE_CHARS = 500          # one recording can hold a whole conversation: translate it in pieces of a few sentences
BATCH_CHARS = 3000         # pieces per AI call, so the answer is never cut short


def _pieces(text: str) -> list[str]:
    out, cur = [], ""
    for sent in _SENTENCE_END.split(text.strip()):
        if cur and len(cur) + len(sent) + 1 > PIECE_CHARS:
            out.append(cur)
            cur = sent
        else:
            cur = f"{cur} {sent}".strip()
        while len(cur) > PIECE_CHARS * 2:             # a very long sentence with no full stop
            cut = cur.rfind(" ", 0, PIECE_CHARS) if " " in cur[:PIECE_CHARS] else PIECE_CHARS
            out.append(cur[:cut].strip())
            cur = cur[cut:].strip()
    if cur:
        out.append(cur)
    return out


def _mostly_english(text: str) -> bool:
    letters = [ch for ch in text if ch.isalpha()]
    return not letters or sum(1 for ch in letters if ch.isascii()) / len(letters) >= 0.75


def turns_to_english(provider: LLMProvider, turns: list[dict], source_lang: str,
                     backup: LLMProvider | None = None) -> tuple[list[dict], dict]:
    """English reading copy of the conversation: [{id, text, flags}] in the same order. Long turns are translated in
    pieces (a few sentences each), several pieces per AI call; a piece that fails is retried on its own, then on the
    backup (larger) model. Numbers are checked like every translation."""
    if source_lang == "en":
        return [{"id": t["id"], "text": t["text"], "flags": []} for t in turns], {}
    names = SUPPORTED_NARRATION_LANGUAGES
    info: dict = {"prompt_version": TRANSLATE_TURNS_PROMPT_VERSION}
    pieces: list[dict] = []                         # {id, turn, speaker, text}
    for t in turns:
        for k, ptext in enumerate(_pieces(t["text"]) if t["text"].strip() else []):
            pieces.append({"id": f"{t['id']}#{k}", "turn": t["id"], "speaker": t["speaker"], "text": ptext})
    got: dict[str, str] = {}

    def batch(prov: LLMProvider, items: list[dict]) -> None:
        user = json.dumps({"source_language": source_lang, "target_language": "en",
                           "turns": [{"id": x["id"], "speaker": x["speaker"], "text": x["text"]} for x in items]},
                          ensure_ascii=False)
        r = prov.complete_json(system=TRANSLATE_TURNS_SYSTEM.format(source_name=names.get(source_lang, source_lang)),
                               user=user, schema=TRANSLATE_TURNS_SCHEMA, schema_name="conversation_english",
                               task="translate_turns")
        for x in r.data.get("turns", []):
            got[str(x.get("id"))] = str(x.get("translation", "")).strip()
        info.update(provider=r.provider, model=r.model)

    group: list[dict] = []
    for x in pieces + [None]:
        if x is not None and (not group or sum(len(g["text"]) for g in group) + len(x["text"]) <= BATCH_CHARS):
            group.append(x)
            continue
        if group:
            try:
                batch(provider, group)
            except Exception:  # noqa: BLE001 - missing pieces are retried below
                pass
        group = [x] if x is not None else []

    def good(pid: str) -> bool:
        return bool(got.get(pid)) and _is_english(got[pid])

    missing = [x for x in pieces if not good(x["id"])]
    if missing and backup is not None:
        try:
            batch(backup, missing)                  # larger model, all missing pieces in one call
        except Exception:  # noqa: BLE001
            pass
    for x in pieces:
        if good(x["id"]):
            continue
        for prov in [p_ for p_ in (provider, backup) if p_ is not None]:
            try:
                text = translate(prov, x["text"], source_lang, "en")[0].strip()
            except Exception:  # noqa: BLE001
                continue
            if text and (_is_english(text) or not got.get(x["id"])):
                got[x["id"]] = text
            if good(x["id"]):
                break

    out = []
    for t in turns:
        mine = [x for x in pieces if x["turn"] == t["id"]]
        parts = [got.get(x["id"], "") for x in mine]
        parts = [p_ if p_ and _mostly_english(p_) else "" for p_ in parts]     # Urdu / Hindi left in: not a translation
        text = " ".join(p_ for p_ in parts if p_).strip()
        if not text:
            out.append({"id": t["id"], "text": "", "flags": [] if not mine else [
                fg.Flag("NOT_CONVERTED", fg.WARNING, "Could not translate this turn into English. Try the refresh button.").to_dict()]})
            continue
        flags = recheck_translation(t["text"], text)
        if len([p_ for p_ in parts if p_]) < len(mine):
            flags.append(fg.Flag("PARTLY_CONVERTED", fg.WARNING,
                                 "Part of this turn could not be translated. Try the refresh button.").to_dict())
        elif not _mostly_english(text):
            flags.append(fg.Flag("NOT_CONVERTED", fg.WARNING,
                                 "Some words were left in the original script.").to_dict())
        out.append({"id": t["id"], "text": text, "flags": flags})
    return out, info
