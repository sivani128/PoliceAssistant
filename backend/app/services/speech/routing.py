"""Pick the speech-to-text service for one utterance.

Whisper (on Groq) handles every app language except Odia, which Whisper does not support: given Odia speech it
writes the words in the nearest language it knows (often Kannada). Odia speech therefore goes to Sarvam AI (Odia =
od-IN, transcribe mode: original language and script, no translation) when SARVAM_API_KEY is set. Every other
language stays on Whisper; Sarvam is otherwise only the last-resort backup inside the provider chain.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)
SARVAM_ONLY = {"or"}          # app languages Whisper cannot write


def transcribe(stt, wav: bytes, language: str, prompt: str | None = None, detect: bool = False,
               expect: tuple = (), settings=None):
    """detect=False: `language` is the language spoken. detect=True: unknown; `expect` lists the languages set for
    this complaint (complainant's, statement) — if Odia is one of them, Sarvam detects instead of Whisper."""
    from app.core.config import get_settings
    s = settings or get_settings()
    odia = (language in SARVAM_ONLY) if not detect else any(x in SARVAM_ONLY for x in expect if x)
    if odia and getattr(s, "sarvam_api_key", None):
        from app.services.speech.sarvam_provider import SarvamSTTProvider
        try:
            r = SarvamSTTProvider.from_settings(s).transcribe(wav, language, None, detect=detect)
            if r.text:
                return r
        except Exception as e:  # noqa: BLE001 - fall back to the normal chain
            log.warning("Sarvam failed for Odia speech (%s); using %s", type(e).__name__, getattr(stt, "name", "stt"))
    return stt.transcribe(wav, language, prompt, detect=detect)
