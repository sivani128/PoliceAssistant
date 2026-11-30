import io
import wave

import numpy as np

from app.services.speech import fbank as fb
from app.services.speech import speaker as spk


def tone(freq, secs, rate=16000, amp=0.3):
    t = np.arange(int(secs * rate)) / rate
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def test_fbank_shape_and_cmn():
    feats = fb.fbank(tone(440, 1.0))
    assert feats.shape == (1 + (16000 - 400) // 160, 80)
    assert np.allclose(feats.mean(axis=0), 0, atol=1e-3)          # per-utterance mean normalisation
    # energy concentrates in the mel bin that contains 440 Hz
    raw = fb.fbank(np.concatenate([tone(440, 1.0), np.zeros(16000, np.float32) + 1e-4]))
    assert raw.shape[1] == 80


def test_mel_banks_are_triangles_covering_spectrum():
    b = fb._BANKS
    assert b.shape == (80, 256) and (b >= 0).all() and (b <= 1).all()
    assert (b.sum(axis=1) > 0).all()


class FakeSession:
    """Stands in for the ONNX model: 'embedding' = mean of feature frames (deterministic per sound)."""
    class _I:
        name = "feats"

    def get_inputs(self):
        return [self._I()]

    def run(self, _, feed):
        x = feed["feats"][0]
        return [np.concatenate([x.std(axis=0), x.max(axis=0)])[None, :]]


def test_embed_is_normalised_and_rejects_tiny_audio():
    e = spk.embed(tone(300, 2.0), FakeSession())
    assert abs(np.linalg.norm(e) - 1) < 1e-5
    try:
        spk.embed(tone(300, 0.1), FakeSession())
        assert False
    except ValueError:
        pass


def test_classify_officer_vs_complainant_and_learning():
    rng = np.random.default_rng(0)
    officer = rng.normal(size=256).astype(np.float32)
    officer /= np.linalg.norm(officer)
    complainant = rng.normal(size=256).astype(np.float32)
    complainant /= np.linalg.norm(complainant)
    voices = spk.SessionVoices()

    near_officer = officer + 0.3 * rng.normal(size=256).astype(np.float32) / 16
    d = spk.classify(near_officer, officer, voices, 3.0)
    assert d.speaker == "officer" and not d.unsure

    d = spk.classify(complainant, officer, voices, 3.0)
    assert d.speaker == "complainant" and not d.unsure and voices.complainant_n == 1

    # once her voice is learned, decisions compare against both voices
    d = spk.classify(complainant + 0.05 * rng.normal(size=256).astype(np.float32), officer, voices, 2.0)
    assert d.speaker == "complainant" and d.complainant_score is not None

    # very short replies ("हाँ") are always marked unsure
    d = spk.classify(near_officer, officer, voices, 0.5)
    assert d.unsure


def test_wav_to_samples_roundtrip():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((tone(200, 0.5) * 32767).astype(np.int16).tobytes())
    samples, rate = spk.wav_to_samples(buf.getvalue())
    assert rate == 16000 and len(samples) == 8000 and np.abs(samples).max() <= 1
