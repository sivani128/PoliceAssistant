"""Automatic speaker detection: is this utterance the officer or someone else?

The officer records a short voice sample once (enrolment, with consent). We keep only an encrypted
voiceprint (a 256-number embedding), never the audio. Each utterance is embedded on the fly and compared
with the officer's voiceprint (cosine similarity). During a session we also learn the complainant's voice
from confident utterances, which sharpens later decisions. Complainant audio and embeddings are never
stored. Uncertain cases (short replies like "हाँ", close scores) are marked so the officer can fix them
with one tap.

Model: WeSpeaker ResNet34-LM (VoxCeleb), ONNX runtime, CPU.
"""
from __future__ import annotations

import io
import threading
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from app.services.speech.fbank import fbank

_lock = threading.Lock()
_session = None
_session_path: str | None = None


def wav_to_samples(wav: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(wav)) as w:
        rate = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return data, rate


def load_session(model_path: str):
    """Lazily load the ONNX model once per process. Returns None if the model file is missing."""
    global _session, _session_path
    with _lock:
        if _session is not None and _session_path == model_path:
            return _session
        if not model_path or not Path(model_path).is_file():
            return None
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        _session = ort.InferenceSession(model_path, sess_options=opts, providers=["CPUExecutionProvider"])
        _session_path = model_path
        return _session


def is_available(model_path: str) -> bool:
    try:
        return load_session(model_path) is not None
    except Exception:
        return False


def embed(samples: np.ndarray, session) -> np.ndarray:
    feats = fbank(samples)
    if feats.shape[0] < 20:
        raise ValueError("Audio too short for a voiceprint")
    inp = session.get_inputs()[0].name
    out = session.run(None, {inp: feats[None, :, :]})[0]
    v = np.asarray(out, dtype=np.float32).reshape(-1)
    return v / (np.linalg.norm(v) + 1e-9)


def cosine(a, b) -> float:
    a, b = np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32)
    return float(a @ b / ((np.linalg.norm(a) * np.linalg.norm(b)) + 1e-9))


@dataclass
class SessionVoices:
    """Per-recording state: running average of the complainant's voice (memory only)."""
    complainant_sum: np.ndarray | None = None
    complainant_n: int = 0
    last_speaker: str | None = None
    extra: dict = field(default_factory=dict)

    def complainant_centroid(self):
        return None if self.complainant_n == 0 else self.complainant_sum / self.complainant_n

    def learn_complainant(self, emb: np.ndarray):
        self.complainant_sum = emb.copy() if self.complainant_sum is None else self.complainant_sum + emb
        self.complainant_n += 1


@dataclass
class Decision:
    speaker: str          # "officer" | "complainant"
    unsure: bool
    officer_score: float
    complainant_score: float | None


def classify(emb: np.ndarray, officer: np.ndarray, voices: SessionVoices, duration_s: float,
             threshold: float = 0.45, margin: float = 0.10, min_seconds: float = 1.2) -> Decision:
    s_off = cosine(emb, officer)
    cent = voices.complainant_centroid()
    s_comp = cosine(emb, cent) if cent is not None else None

    if s_comp is not None:
        speaker = "officer" if s_off > s_comp else "complainant"
        unsure = abs(s_off - s_comp) < margin
    else:
        speaker = "officer" if s_off >= threshold else "complainant"
        unsure = abs(s_off - threshold) < margin
    if duration_s < min_seconds:
        unsure = True
    if speaker == "complainant" and not unsure and s_off < threshold - margin:
        voices.learn_complainant(emb)        # only confident utterances teach the session
    voices.last_speaker = speaker
    return Decision(speaker, unsure, round(s_off, 3), round(s_comp, 3) if s_comp is not None else None)
