from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass
class TranscriptionResult:
    text: str
    confidence: float | None
    duration_ms: int
    provider: str
    model: str
    language: str | None = None      # ISO 639-1 code of the language actually spoken (when detected)


class STTProvider(Protocol):
    name: str

    def transcribe(self, wav: bytes, language: str, prompt: str | None = None,
                   detect: bool = False) -> TranscriptionResult:
        """Transcribe one utterance in its ORIGINAL language/script (never translate).

        detect=True: identify the spoken language (returned in result.language); `language` is a fallback.
        """
        ...


def get_stt_provider() -> STTProvider:
    from app.core.config import get_settings
    s = get_settings()
    if s.provider_status()["stt"] != "mock":  # falls back to the mock when the key is not set
        from app.services.speech.whisper_provider import WhisperProvider
        return WhisperProvider.from_settings(s)
    from app.services.speech.mock_provider import MockSTTProvider
    return MockSTTProvider()
