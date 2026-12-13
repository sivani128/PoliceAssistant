"""Minimal WAV validation (the browser sends PCM16 mono WAV utterances)."""
from __future__ import annotations

import io
import wave


class InvalidAudio(ValueError):
    pass


def inspect_wav(data: bytes, max_seconds: int, max_bytes: int) -> int:
    """Validate and return duration in ms."""
    if len(data) > max_bytes:
        raise InvalidAudio("Utterance too large")
    try:
        with wave.open(io.BytesIO(data)) as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1:
                raise InvalidAudio("Expected 16-bit mono PCM WAV")
            duration_ms = int(w.getnframes() / w.getframerate() * 1000)
    except wave.Error as e:
        raise InvalidAudio(f"Not a valid WAV file: {e}") from e
    if duration_ms > max_seconds * 1000:
        raise InvalidAudio("Utterance too long")
    if duration_ms < 300:
        raise InvalidAudio("Utterance too short")
    return duration_ms


async def read_limited(upload, max_bytes: int) -> bytes:
    """Read an uploaded file but stop as soon as it is larger than max_bytes (never loads a huge upload)."""
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise InvalidAudio("Recording too large")
    return data
