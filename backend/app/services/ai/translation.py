from __future__ import annotations

import json

from app.services.ai import fact_guard as fg
from app.services.ai.llm_base import LLMProvider
from app.services.ai.prompts import TRANSLATE_PROMPT_VERSION, TRANSLATE_SCHEMA, TRANSLATE_SYSTEM
from app.services.lexicon import SUPPORTED_NARRATION_LANGUAGES


def translate(provider: LLMProvider, source_text: str, source_lang: str, target_lang: str) -> tuple[str, list[dict], dict]:
    names = SUPPORTED_NARRATION_LANGUAGES
    system = TRANSLATE_SYSTEM.format(source_name=names.get(source_lang, source_lang),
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
