from __future__ import annotations

import json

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


def turns_to_english(provider: LLMProvider, turns: list[dict], source_lang: str) -> tuple[list[dict], dict]:
    """English reading copy of the conversation: [{id, text, flags}] in the same order. One AI call for all turns;
    any turn missing from the answer is translated on its own. Numbers are checked like every translation."""
    if source_lang == "en":
        return [{"id": t["id"], "text": t["text"], "flags": []} for t in turns], {}
    names = SUPPORTED_NARRATION_LANGUAGES
    got: dict[str, str] = {}
    info: dict = {"prompt_version": TRANSLATE_TURNS_PROMPT_VERSION}
    if turns:
        user = json.dumps({"source_language": source_lang, "target_language": "en",
                           "turns": [{"id": t["id"], "speaker": t["speaker"], "text": t["text"]} for t in turns]},
                          ensure_ascii=False)
        try:
            r = provider.complete_json(system=TRANSLATE_TURNS_SYSTEM.format(source_name=names.get(source_lang, source_lang)),
                                       user=user, schema=TRANSLATE_TURNS_SCHEMA, schema_name="conversation_english",
                                       task="translate_turns")
            got = {str(x.get("id")): str(x.get("translation", "")).strip() for x in r.data.get("turns", [])}
            info.update(provider=r.provider, model=r.model, latency_ms=r.latency_ms)
        except Exception:  # noqa: BLE001 - fall back to one call per turn below
            got = {}
    out = []
    for t in turns:
        text = got.get(t["id"]) or ""
        if text and not _is_english(text):
            text = ""                                   # Urdu / Hindi left in: translate this turn on its own
        if not text and t["text"].strip():
            try:
                text = translate(provider, t["text"], source_lang, "en")[0]
            except Exception:  # noqa: BLE001
                text = ""
        if text and not _is_english(text):
            text = ""
        flags = recheck_translation(t["text"], text) if text else [
            fg.Flag("NOT_CONVERTED", fg.WARNING, "Could not translate this turn into English. Try the refresh button.").to_dict()]
        out.append({"id": t["id"], "text": text, "flags": flags})
    return out, info
