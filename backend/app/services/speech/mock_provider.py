from app.services.speech.stt_base import TranscriptionResult


class MockSTTProvider:
    """Offline placeholder. Officers can still type or correct segments in the UI."""
    name = "mock"

    def transcribe(self, wav: bytes, language: str, prompt: str | None = None,
                   detect: bool = False) -> TranscriptionResult:
        # No real recognition without an API key. Officer replaces this with what was said.
        return TranscriptionResult(text=f"[speech {len(wav) // 32000}s — AI key not set, so speech is not transcribed. Type what was said.]",
                                   confidence=None, duration_ms=0,
                                   provider="mock", model="mock", language=language)
