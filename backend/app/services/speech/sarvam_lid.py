"""Language identification with Sarvam AI (Indian-language speech service).

Whisper's own language guess on one short turn is unreliable for Indian languages (Marathi heard as Hindi,
Kannada as Telugu, romanised speech as English). When SARVAM_API_KEY is set, Sarvam's speech-to-text is asked to
auto-detect the language (language_code "unknown"); it returns the language and a probability. Only the language is
used — the transcript still comes from the main speech-to-text, now told which language to expect.
Any failure (no key, network, low confidence) returns None and the app falls back to Whisper's guess.
"""
from __future__ import annotations

from dataclasses import dataclass

# Sarvam's BCP-47 codes -> this app's codes (Odia is "or" here, "od-IN" at Sarvam)
_CODES = {"hi-IN": "hi", "bn-IN": "bn", "kn-IN": "kn", "ml-IN": "ml", "mr-IN": "mr", "od-IN": "or", "pa-IN": "pa",
          "ta-IN": "ta", "te-IN": "te", "en-IN": "en", "gu-IN": "gu", "as-IN": "as", "ur-IN": "ur", "ne-IN": "ne"}


@dataclass
class LanguageGuess:
    language: str | None          # app code, e.g. "kn"; None if Sarvam could not tell
    probability: float | None
    transcript: str               # Sarvam's own transcript (used only for "said a language name" answers)


def to_app_code(code: str | None) -> str | None:
    if not code:
        return None
    return _CODES.get(code) or (code.split("-")[0].lower() if "-" in code else code.lower())


def detect(wav: bytes, api_key: str, url: str, post=None, timeout: float = 20.0) -> LanguageGuess:
    """Ask Sarvam which language is spoken. `post` is injectable for tests (defaults to httpx.post)."""
    if post is None:
        import httpx
        post = httpx.post
    r = post(url, headers={"api-subscription-key": api_key},
             files={"file": ("utterance.wav", wav, "audio/wav")},
             data={"language_code": "unknown", "mode": "transcribe"}, timeout=timeout)
    r.raise_for_status()
    j = r.json()
    prob = j.get("language_probability")
    return LanguageGuess(language=to_app_code(j.get("language_code")),
                         probability=float(prob) if isinstance(prob, (int, float)) else None,
                         transcript=str(j.get("transcript") or ""))


def detect_or_none(wav: bytes, settings) -> LanguageGuess | None:
    """Sarvam's guess when it is configured, answers and is confident enough; otherwise None (never raises)."""
    key = getattr(settings, "sarvam_api_key", None)
    if not key:
        return None
    try:
        g = detect(wav, key, settings.sarvam_stt_url)
    except Exception:  # noqa: BLE001 - any failure: fall back to Whisper's guess
        return None
    if not g.language or (g.probability is not None and g.probability < settings.sarvam_min_probability):
        return LanguageGuess(None, g.probability, g.transcript)
    return g
