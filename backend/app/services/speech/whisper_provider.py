"""Whisper via OpenAI or Azure OpenAI.

Notes for Indian languages
* Always pass `language` so Whisper transcribes in the original script instead of
  translating/transliterating.
* Whisper does not reliably support Odia; for `or` we omit the language hint and
  the UI warns the officer. A Bhashini / IndicConformer provider should be added
  behind the same STTProvider interface (roadmap v1.1).
* `prompt` carries the tail of the previous segment for continuity of names/spellings.
"""
from __future__ import annotations

import math

from app.services.speech import hallucination

from app.services.speech.stt_base import TranscriptionResult

WHISPER_LANGS = {"hi", "bn", "mr", "ta", "te", "kn", "ml", "pa", "gu", "en", "ur", "as"}
WHISPER_NAMES = {"hindi": "hi", "bengali": "bn", "marathi": "mr", "tamil": "ta", "telugu": "te", "kannada": "kn",
                 "malayalam": "ml", "punjabi": "pa", "panjabi": "pa", "gujarati": "gu", "english": "en", "urdu": "ur",
                 "assamese": "as", "odia": "or", "oriya": "or", "nepali": "ne", "sanskrit": "sa"}


def to_code(lang: str | None) -> str | None:
    if not lang:
        return None
    lang = lang.strip().lower()
    return lang if len(lang) == 2 else WHISPER_NAMES.get(lang)


class WhisperProvider:
    name = "whisper"

    def __init__(self, client, model: str):
        self._client = client
        self.model = model

    @classmethod
    def from_settings(cls, s, provider: str | None = None):
        which = provider or s.stt_provider          # the main provider, or the one used as backup
        if which in ("groq", "groq-turbo"):  # groq-turbo: the backup speech model on the same Groq key
            from openai import OpenAI
            if not s.groq_api_key:
                raise RuntimeError("GROQ_API_KEY is required for STT_PROVIDER=groq")
            turbo = which == "groq-turbo"
            p = cls(OpenAI(api_key=s.groq_api_key, base_url=s.groq_base_url, timeout=s.llm_timeout_seconds,
                           max_retries=1), s.groq_whisper_fallback_model if turbo else s.groq_whisper_model)
            p.name = "groq-whisper-turbo" if turbo else "groq-whisper"
            return p
        if which == "azure":
            from openai import AzureOpenAI
            client = AzureOpenAI(azure_endpoint=s.azure_openai_endpoint, api_key=s.azure_openai_api_key,
                                 api_version=s.azure_openai_api_version, timeout=s.llm_timeout_seconds)
            return cls(client, s.azure_openai_whisper_deployment or "whisper")
        from openai import OpenAI
        return cls(OpenAI(api_key=s.openai_api_key, timeout=s.llm_timeout_seconds), s.openai_whisper_model)

    def transcribe(self, wav: bytes, language: str, prompt: str | None = None,
                   detect: bool = False) -> TranscriptionResult:
        kwargs = {"model": self.model, "file": ("utterance.wav", wav, "audio/wav"),
                  "response_format": "verbose_json", "temperature": 0}
        if not detect and language in WHISPER_LANGS:
            kwargs["language"] = language
        if prompt and not detect:
            kwargs["prompt"] = prompt[-200:]
        r = self._client.audio.transcriptions.create(**kwargs)
        segs = getattr(r, "segments", None) or []
        conf = None
        if segs:
            lp = [getattr(s, "avg_logprob", None) if not isinstance(s, dict) else s.get("avg_logprob") for s in segs]
            lp = [x for x in lp if x is not None]
            if lp:
                conf = round(math.exp(sum(lp) / len(lp)), 3)
        duration = getattr(r, "duration", None)
        # when asked to detect, report only what Whisper detected: never the hint, which would look like a detection
        spoken = to_code(getattr(r, "language", None)) if detect else language
        # a cough or a noise must not become "धन्यवाद" / "Thank you" (see hallucination.py)
        text, _ = hallucination.clean(r.text or "", segs)
        return TranscriptionResult(text=text, confidence=conf,
                                   duration_ms=int(float(duration) * 1000) if duration else 0,
                                   provider=self.name, model=self.model, language=spoken if detect else language)
