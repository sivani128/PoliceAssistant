import base64
import io
import wave

import pytest

from app.services.speech.stt_base import FallbackSTTProvider, TranscriptionResult
from app.services.speech.wispr_provider import WisprFlowProvider, build_request


def _wav(seconds=1.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buf.getvalue()


class Failing:
    name = "groq-whisper"

    def transcribe(self, wav, language, prompt=None, detect=False):
        raise RuntimeError("429 rate limit")


class Fixed:
    name = "backup"

    def __init__(self):
        self.calls = []

    def transcribe(self, wav, language, prompt=None, detect=False):
        self.calls.append((language, detect))
        return TranscriptionResult(text="मेरा पर्स चोरी हो गया", confidence=None, duration_ms=1000,
                                   provider="backup", model="m", language="hi")


def test_backup_used_when_main_fails():
    backup = Fixed()
    r = FallbackSTTProvider(Failing(), backup).transcribe(_wav(), "hi", None, detect=True)
    assert r.text == "मेरा पर्स चोरी हो गया"
    assert r.provider == "backup (fallback)"
    assert backup.calls == [("hi", True)]


def test_main_used_when_it_works():
    main, backup = Fixed(), Fixed()
    FallbackSTTProvider(main, backup).transcribe(_wav(), "ta")
    assert main.calls and not backup.calls


def test_wispr_request_and_response():
    wav = _wav(2.0)
    body = build_request(wav, "pa", "पिछला", detect=False)
    assert base64.b64decode(body["audio"]) == wav
    assert body["language"] == ["pa"]                       # forces Punjabi
    assert "language" not in build_request(wav, "pa", None, detect=True)  # auto-detect

    seen = {}

    class Resp:
        status_code = 200

        def json(self):
            return {"text": " ਮੇਰਾ ਬਟੂਆ ਚੋਰੀ ਹੋ ਗਿਆ ", "detected_language": "pa", "id": "x"}

    def fake_post(url, json, headers, timeout):
        seen.update(url=url, headers=headers)
        return Resp()

    r = WisprFlowProvider("KEY", post=fake_post).transcribe(wav, "hi", detect=True)
    assert r.text == "ਮੇਰਾ ਬਟੂਆ ਚੋਰੀ ਹੋ ਗਿਆ" and r.language == "pa" and r.duration_ms == 2000
    assert seen["headers"]["Authorization"] == "Bearer KEY"


def test_wispr_error_raises_so_fallback_can_react():
    class Bad:
        status_code = 401

        def json(self):
            return {"detail": "unauthorized"}

    with pytest.raises(RuntimeError):
        WisprFlowProvider("K", post=lambda *a, **k: Bad()).transcribe(_wav(), "hi")


def test_groq_turbo_is_the_backup_on_the_same_key():
    import sys, types
    from types import SimpleNamespace as NS
    oa = types.ModuleType("openai")

    class OpenAI:
        def __init__(self, **kw):
            self.kw = kw
    oa.OpenAI = OpenAI
    saved = sys.modules.get("openai")
    sys.modules["openai"] = oa
    try:
        from app.services.speech.whisper_provider import WhisperProvider
        s = NS(groq_api_key="k", groq_base_url="u", llm_timeout_seconds=60, stt_provider="groq",
               groq_whisper_model="whisper-large-v3", groq_whisper_fallback_model="whisper-large-v3-turbo")
        main, backup = WhisperProvider.from_settings(s), WhisperProvider.from_settings(s, "groq-turbo")
        assert (main.name, main.model) == ("groq-whisper", "whisper-large-v3")
        assert (backup.name, backup.model) == ("groq-whisper-turbo", "whisper-large-v3-turbo")
    finally:
        if saved is not None:
            sys.modules["openai"] = saved
        else:
            del sys.modules["openai"]
