"""Sarvam AI speech-to-text (built for Indian languages): the MAIN speech-to-text when SARVAM_API_KEY is set
(SARVAM_PRIMARY_STT, default on), with Groq Whisper as the automatic backup. Mode "transcribe" keeps the original
language and script (no translation); language_code "unknown" lets Sarvam identify the language.
"""
from __future__ import annotations

from app.services.speech.sarvam_lid import to_app_code
from app.services.speech.stt_base import TranscriptionResult

# this app's codes -> Sarvam's codes
_TO_SARVAM = {"hi": "hi-IN", "bn": "bn-IN", "kn": "kn-IN", "ml": "ml-IN", "mr": "mr-IN", "or": "od-IN", "pa": "pa-IN",
              "ta": "ta-IN", "te": "te-IN", "en": "en-IN", "gu": "gu-IN"}


class SarvamSTTProvider:
    name = "sarvam"

    def __init__(self, api_key: str, url: str, post=None, timeout: float = 30.0):
        self.api_key, self.url, self.timeout = api_key, url, timeout
        self._post = post

    @classmethod
    def from_settings(cls, s) -> "SarvamSTTProvider":
        return cls(s.sarvam_api_key, s.sarvam_stt_url)

    def transcribe(self, wav: bytes, language: str, prompt: str | None = None,
                   detect: bool = False) -> TranscriptionResult:
        post = self._post
        if post is None:
            import httpx
            post = httpx.post
        code = "unknown" if detect else _TO_SARVAM.get(language, "unknown")
        r = post(self.url, headers={"api-subscription-key": self.api_key},
                 files={"file": ("utterance.wav", wav, "audio/wav")},
                 data={"language_code": code, "mode": "transcribe"}, timeout=self.timeout)
        r.raise_for_status()
        j = r.json()
        spoken = to_app_code(j.get("language_code")) if detect else language
        from app.services.speech import hallucination
        text, _ = hallucination.clean(str(j.get("transcript") or ""), None)   # a cough is not "धन्यवाद"
        return TranscriptionResult(text=text, confidence=None, duration_ms=0,   # 0: the app measures the audio itself
                                   provider="sarvam", model=str(j.get("model") or "sarvam-stt"),
                                   language=spoken or language)
