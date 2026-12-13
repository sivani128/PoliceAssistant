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
