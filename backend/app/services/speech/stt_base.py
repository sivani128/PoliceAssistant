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


class FallbackSTTProvider:
    """Try the main speech-to-text service; if it fails (outage, rate limit, network), use the backup."""

    def __init__(self, primary: STTProvider, backup: STTProvider):
        self.primary, self.backup = primary, backup
        self.name = f"{primary.name}+{backup.name}"

    def transcribe(self, wav: bytes, language: str, prompt: str | None = None,
                   detect: bool = False) -> TranscriptionResult:
        try:
            result = self.primary.transcribe(wav, language, prompt, detect=detect)
            # nothing recognised in a recording of more than a second: let the backup try before giving up
            if result.text.strip() or len(wav) < 44 + 32000:
                return result
            raise ValueError("main speech-to-text returned no words")
        except Exception as primary_error:  # noqa: BLE001 - any failure of the main service
            import logging
            logging.getLogger(__name__).warning("Main speech-to-text failed (%s); using %s",
                                                type(primary_error).__name__, self.backup.name)
            result = self.backup.transcribe(wav, language, prompt, detect=detect)
            result.provider = f"{result.provider} (fallback)"
            return result


def _provider(s, which: str) -> STTProvider:
    if which == "sarvam":
        from app.services.speech.sarvam_provider import SarvamSTTProvider
        return SarvamSTTProvider.from_settings(s)
    if which == "wispr":
        from app.services.speech.wispr_provider import WisprFlowProvider
        return WisprFlowProvider.from_settings(s)
    from app.services.speech.whisper_provider import WhisperProvider
    return WhisperProvider.from_settings(s, which)


def get_stt_provider() -> STTProvider:
    from app.core.config import get_settings
    s = get_settings()
    st = s.provider_status()                   # "stt" is already the backup when the main service has no key
    if st["stt"] != "mock":
        chain = _provider(s, st["stt"])
        if st["stt_fallback"]:
            chain = FallbackSTTProvider(chain, _provider(s, st["stt_fallback"]))
        if getattr(s, "sarvam_api_key", None) and st["stt"] != "sarvam":
            # last resort only: Sarvam is used for a recording just when every Groq speech model has failed
            from app.services.speech.sarvam_provider import SarvamSTTProvider
            chain = FallbackSTTProvider(chain, SarvamSTTProvider.from_settings(s))
        return chain
    from app.services.speech.mock_provider import MockSTTProvider
    return MockSTTProvider()
