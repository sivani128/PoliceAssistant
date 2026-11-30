"""Officer voiceprint storage (encrypted) and loading."""
from __future__ import annotations

import uuid

import numpy as np
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.core.errors import Unprocessable
from app.models import OfficerVoiceprint, User
from app.services.complaint_service import key_provider
from app.services.speech import speaker

MODEL_NAME = "wespeaker-voxceleb-resnet34-LM"
MIN_ENROL_SECONDS = 8


def _ctx(user_id: uuid.UUID) -> str:
    return f"voiceprint:{user_id}"


def available() -> bool:
    return speaker.is_available(get_settings().speaker_model_path)


def enrol(db: Session, user: User, wav: bytes) -> OfficerVoiceprint:
    session = speaker.load_session(get_settings().speaker_model_path)
    if session is None:
        raise Unprocessable("Automatic speaker detection is not installed on this server")
    samples, rate = speaker.wav_to_samples(wav)
    if rate != 16000:
        raise Unprocessable("Expected 16 kHz audio")
    if len(samples) / rate < MIN_ENROL_SECONDS:
        raise Unprocessable(f"Please speak for at least {MIN_ENROL_SECONDS} seconds")
    emb = speaker.embed(samples, session)
    dek = crypto.new_dek()
    vp = db.get(OfficerVoiceprint, user.id) or OfficerVoiceprint(user_id=user.id)
    vp.wrapped_dek = key_provider().wrap(dek, _ctx(user.id))
    vp.embedding_enc = crypto.encrypt_json(dek, [round(float(x), 6) for x in emb], _ctx(user.id))
    vp.model_name = MODEL_NAME
    db.add(vp)
    db.flush()
    return vp


def load(db: Session, user_id: uuid.UUID) -> np.ndarray | None:
    vp = db.get(OfficerVoiceprint, user_id)
    if not vp:
        return None
    dek = key_provider().unwrap(vp.wrapped_dek, _ctx(user_id))
    return np.asarray(crypto.decrypt_json(dek, vp.embedding_enc, _ctx(user_id)), dtype=np.float32)


def delete(db: Session, user_id: uuid.UUID) -> bool:
    vp = db.get(OfficerVoiceprint, user_id)
    if not vp:
        return False
    db.delete(vp)
    return True
