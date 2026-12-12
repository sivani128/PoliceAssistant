"""Wispr Flow API speech-to-text (REST, API-key auth).

Used as an automatic fallback when the main speech-to-text service fails (outage, rate limit, network), or as the
main provider with STT_PROVIDER=wispr. API access is granted by Wispr on approval; set WISPR_API_KEY.
Request: base64 16 kHz WAV, optional language list (one code forces that language; omitted = auto-detect).
Response: "text" and "detected_language".
"""
from __future__ import annotations

import base64
import io
import wave
from typing import Callable

from app.services.speech.stt_base import TranscriptionResult
from app.services.speech.whisper_provider import to_code

DEFAULT_URL = "https://platform-api.wisprflow.ai/api/v1/dash/api"


def _duration_ms(wav: bytes) -> int:
    try:
        with wave.open(io.BytesIO(wav)) as w:
            return int(w.getnframes() / float(w.getframerate()) * 1000)
    except (wave.Error, EOFError, ZeroDivisionError):
        return 0


def build_request(wav: bytes, language: str, prompt: str | None, detect: bool) -> dict:
    body: dict = {
        "audio": base64.b64encode(wav).decode("ascii"),
        "context": {"app": {"type": "other"}, "dictionary_context": []},
    }
    if not detect and language:
        body["language"] = [language]            # one code forces the language (no translation)
    if prompt and not detect:
        body["context"]["textbox_contents"] = {"before_text": prompt[-200:], "selected_text": "", "after_text": ""}
    return body


class WisprFlowProvider:
    name = "wispr-flow"
    model = "flow-api"

    def __init__(self, api_key: str, url: str = DEFAULT_URL, timeout: float = 60,
                 post: Callable[..., object] | None = None):
        self._key = api_key
        self._url = url
        self._timeout = timeout
        self._post = post                          # injectable for tests; defaults to httpx.post

    @classmethod
    def from_settings(cls, s) -> "WisprFlowProvider":
        if not s.wispr_api_key:
            raise RuntimeError("WISPR_API_KEY is required for the Wispr Flow provider")
        return cls(s.wispr_api_key, s.wispr_api_url, s.llm_timeout_seconds)

    def transcribe(self, wav: bytes, language: str, prompt: str | None = None,
                   detect: bool = False) -> TranscriptionResult:
        post = self._post
        if post is None:
            import httpx
            post = httpx.post
        r = post(self._url, json=build_request(wav, language, prompt, detect),
                 headers={"Authorization": f"Bearer {self._key}"}, timeout=self._timeout)
        status = getattr(r, "status_code", 200)
        if status >= 400:
            raise RuntimeError(f"Wispr Flow API error {status}")
        data = r.json()
        spoken = to_code(data.get("detected_language")) if detect else language
        return TranscriptionResult(text=(data.get("text") or "").strip(), confidence=None,
                                   duration_ms=_duration_ms(wav), provider=self.name, model=self.model,
                                   language=spoken or language)
