from types import SimpleNamespace

from app.services.speech import sarvam_lid


class Resp:
    def __init__(self, j, status=200):
        self._j, self.status_code = j, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def json(self):
        return self._j


def settings(key="k"):
    return SimpleNamespace(sarvam_api_key=key, sarvam_stt_url="https://api.sarvam.ai/speech-to-text",
                           sarvam_min_probability=0.5)


def test_request_and_code_mapping():
    seen = {}

    def post(url, headers, files, data, timeout):
        seen.update(url=url, headers=headers, data=data, name=files["file"][0])
        return Resp({"transcript": "ನನ್ನ ಹೆಸರು ರವಿ", "language_code": "kn-IN", "language_probability": 0.93})
    g = sarvam_lid.detect(b"RIFF", "secret", "https://api.sarvam.ai/speech-to-text", post=post)
    assert (g.language, g.probability) == ("kn", 0.93)
    assert seen["headers"] == {"api-subscription-key": "secret"} and seen["data"]["language_code"] == "unknown"
    assert sarvam_lid.to_app_code("od-IN") == "or" and sarvam_lid.to_app_code("mr-IN") == "mr"


def test_falls_back_quietly(monkeypatch):
    assert sarvam_lid.detect_or_none(b"x", settings(key=None)) is None            # no key: Whisper as before

    def boom(*a, **k):
        raise RuntimeError("network")
    monkeypatch.setattr(sarvam_lid, "detect", boom)
    assert sarvam_lid.detect_or_none(b"x", settings()) is None                     # failure: Whisper as before


def test_low_confidence_is_not_used(monkeypatch):
    monkeypatch.setattr(sarvam_lid, "detect", lambda *a, **k: sarvam_lid.LanguageGuess("te", 0.3, "x"))
    g = sarvam_lid.detect_or_none(b"x", settings())
    assert g.language is None
    monkeypatch.setattr(sarvam_lid, "detect", lambda *a, **k: sarvam_lid.LanguageGuess("mr", 0.8, "x"))
    assert sarvam_lid.detect_or_none(b"x", settings()).language == "mr"



def test_sarvam_is_only_the_last_resort_for_recordings():
    from app.services.speech.stt_base import FallbackSTTProvider, TranscriptionResult
    from app.services.speech.sarvam_provider import SarvamSTTProvider
    sent = []

    def post(url, headers, files, data, timeout):
        sent.append(data)
        return Resp({"transcript": " ನನ್ನ ಮೊಬೈಲ್ ಕಳುವಾಗಿದೆ ", "language_code": "kn-IN"})

    class Groq:
        def __init__(self, fail): self.fail, self.name = fail, "groq"
        def transcribe(self, wav, language, prompt=None, detect=False):
            if self.fail:
                raise RuntimeError("groq down")
            return TranscriptionResult("groq text", None, 1, "groq", "whisper", language)

    sarvam = SarvamSTTProvider("k", "https://api.sarvam.ai/speech-to-text", post=post)
    ok = FallbackSTTProvider(FallbackSTTProvider(Groq(False), Groq(False)), sarvam)
    assert ok.transcribe(b"x", "kn").text == "groq text" and sent == []          # Groq works: Sarvam untouched
    down = FallbackSTTProvider(FallbackSTTProvider(Groq(True), Groq(True)), sarvam)
    r = down.transcribe(b"x", "or")
    assert r.text == "ನನ್ನ ಮೊಬೈಲ್ ಕಳುವಾಗಿದೆ" and "fallback" in r.provider
    assert sent[-1] == {"language_code": "od-IN", "mode": "transcribe"}          # told the language, no translation
    assert down.transcribe(b"x", "kn", detect=True).language == "kn" and sent[-1]["language_code"] == "unknown"



def test_only_odia_recordings_go_to_sarvam(monkeypatch):
    from app.services.speech import routing
    from app.services.speech.stt_base import TranscriptionResult
    sent = []

    def post(url, headers, files, data, timeout):
        sent.append(data)
        return Resp({"transcript": "ମୋ ମୋବାଇଲ ଚୋରି ହୋଇଗଲା", "language_code": "od-IN"})

    import httpx
    monkeypatch.setattr(httpx, "post", post)

    class Whisper:
        name = "groq"
        def transcribe(self, wav, language, prompt=None, detect=False):
            return TranscriptionResult("whisper text", None, 1, "groq", "whisper-large-v3", language)

    s, w = settings(), Whisper()
    for lang in ("hi", "kn", "mr", "en", "bn"):                      # every other language: Whisper only
        assert routing.transcribe(w, b"x", lang, settings=s).text == "whisper text"
    assert sent == []
    r = routing.transcribe(w, b"x", "or", settings=s)                # Odia: Sarvam, told it is Odia
    assert r.text == "ମୋ ମୋବାଇଲ ଚୋରି ହୋଇଗଲା" and r.provider == "sarvam" and r.language == "or"
    assert sent[-1] == {"language_code": "od-IN", "mode": "transcribe"}
    r = routing.transcribe(w, b"x", "hi", detect=True, expect=("or", "hi"), settings=s)   # auto-detect, Odia complaint
    assert r.provider == "sarvam" and r.language == "or" and sent[-1]["language_code"] == "unknown"
    assert routing.transcribe(w, b"x", "hi", detect=True, expect=("hi", "hi"), settings=s).text == "whisper text"
    assert routing.transcribe(w, b"x", "or", settings=settings(key=None)).text == "whisper text"   # no key: Whisper
    monkeypatch.setattr(httpx, "post", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    assert routing.transcribe(w, b"x", "or", settings=s).text == "whisper text"                    # Sarvam down


def test_sarvam_is_the_main_speech_to_text_when_its_key_is_set(monkeypatch):
    from app.core.config import Settings
    from app.services.speech import stt_base
    from app.services.speech.sarvam_provider import SarvamSTTProvider
    s = Settings(stt_provider="groq", groq_api_key="g", sarvam_api_key="k")
    st = s.provider_status()
    assert st["stt"] == "sarvam" and st["stt_fallback"] == "groq" and st["stt_last_resort"] is None
    monkeypatch.setattr("app.core.config.get_settings", lambda: s)
    chain = stt_base.get_stt_provider()
    assert isinstance(chain, stt_base.FallbackSTTProvider) and isinstance(chain.primary, SarvamSTTProvider)
    assert chain.backup.name.startswith("groq") or "whisper" in type(chain.backup).__name__.lower()
    off = Settings(stt_provider="groq", groq_api_key="g", sarvam_api_key="k", sarvam_primary_stt=False).provider_status()
    assert off["stt"] == "groq" and off["stt_last_resort"] == "sarvam"
    assert Settings(stt_provider="groq", groq_api_key="g").provider_status()["stt"] == "groq"   # no key: Whisper


def test_sarvam_text_gets_the_cough_filter():
    from app.services.speech.sarvam_provider import SarvamSTTProvider
    p = SarvamSTTProvider("k", "u", post=lambda *a, **k: Resp({"transcript": "धन्यवाद।", "language_code": "hi-IN"}))
    assert p.transcribe(b"x", "hi").text == ""
    p = SarvamSTTProvider("k", "u", post=lambda *a, **k: Resp({"transcript": "मेरा फोन चोरी हो गया", "language_code": "hi-IN"}))
    r = p.transcribe(b"x", "hi", detect=True)
    assert r.text == "मेरा फोन चोरी हो गया" and r.language == "hi" and r.duration_ms == 0


def test_backup_tries_when_main_returns_no_words():
    from app.services.speech.stt_base import FallbackSTTProvider, TranscriptionResult

    class P:
        def __init__(self, name, text): self.name, self.text = name, text
        def transcribe(self, wav, language, prompt=None, detect=False):
            return TranscriptionResult(text=self.text, confidence=None, duration_ms=0, provider=self.name, model="m", language=language)
    chain = FallbackSTTProvider(P("sarvam", ""), P("groq", "मेरी बाइक चोरी हो गई"))
    r = chain.transcribe(b"x" * 64000, "hi")                  # 2 seconds of audio, nothing from the main service
    assert r.text == "मेरी बाइक चोरी हो गई" and "fallback" in r.provider
    assert chain.transcribe(b"x" * 1000, "hi").text == ""     # a click: no second call needed


def test_story_tile_kept_when_quote_is_close_but_not_exact():
    from app.services.ai import storyboard
    from app.services.ai.llm_base import LLMResult

    class P:
        def complete_json(self, **k):
            return LLMResult(data={"slots": [{"key": "where", "value": "घर के बाहर", "quote": "माझी बाईक घराबाहेरून चोरीला"}]},
                             provider="p", model="m", latency_ms=1)
    turns = [{"id": "s1", "speaker": "conversation", "text": "काल रात्री माझी बाईक घराबाहेरून चोरीला गेली."}]
    slots = {s["key"]: s for s in storyboard.build(P(), turns, "hi")}
    assert slots["where"]["value"] == "घर के बाहर" and slots["where"]["segment_id"] == "s1"
    assert slots["when"]["value"] == ""
