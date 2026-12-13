"""Voice help on the New Complaint page: choose the complainant's language and the type of matter by speaking.

For complainants who cannot read: they speak, the app suggests, the officer confirms. Audio is never stored and
nothing is written to any complaint until the officer presses "Create".
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.rbac import client_ip, content_user
from app.db.session import SessionLocal
from app.models import User
from app.services import audit, intake
from app.services.ai.llm_base import AIUnavailable, get_llm_provider
from app.services.speech import sarvam_lid
from app.services.speech.stt_base import get_stt_provider
from app.services.speech.wav import InvalidAudio, inspect_wav, read_limited
from app.services.speech import routing as route

router = APIRouter(prefix="/intake", tags=["intake"])


def _run(user_id: uuid.UUID, wav: bytes, purpose: str, hint: str | None, ip: str | None) -> dict:
    s = get_settings()
    if s.provider_status()["stt"] == "mock":
        raise HTTPException(503, "AI key not set, so speech cannot be recognised. Please choose from the list.")
    try:
        duration = inspect_wav(wav, s.max_utterance_seconds, s.max_utterance_bytes)
    except InvalidAudio as e:
        raise HTTPException(422, str(e)) from e
    if purpose == "language":
        # Sarvam (built for Indian languages) decides the language when its key is set
        g = sarvam_lid.detect_or_none(wav, s)
        lang = intake.DETECTED_ALIASES.get(g.language or "", g.language) if g else None
        if g and (lang in intake.SUPPORTED or intake.named_language(g.transcript)):
            named = intake.named_language(g.transcript)
            out = {"heard": g.transcript.strip(), "language": named or lang, "how": "named" if named else "sarvam"}
            _audit(user_id, ip, {"purpose": purpose, "duration_ms": duration, "provider": "sarvam",
                                 "language": out["language"], "how": out["how"], "probability": g.probability})
            return out
    stt = get_stt_provider()
    if purpose == "matter" and hint in intake.SUPPORTED:
        # The language is already known: listen in it, with the words to expect, instead of guessing the language
        # from a few words (a single "चोरी" can otherwise come back as "Giori").
        result = route.transcribe(stt, wav, hint, intake.MATTER_HINTS.get(hint), detect=False)
    else:
        result = stt.transcribe(wav, hint if hint in intake.SUPPORTED else "hi", None, detect=True)
    heard = (result.text or "").strip()
    out: dict = {"heard": heard}
    details: dict = {"purpose": purpose, "duration_ms": duration, "provider": result.provider, "model": result.model}
    if purpose == "language":
        lang, how = intake.pick_language(result.language, heard)
        out.update(language=lang, how=how)
        details.update(language=lang, how=how)
    else:
        cat, clear, how = None, False, "none"
        if heard:
            try:
                cat, clear, info = intake.ai_category(get_llm_provider(), heard)
                how = "ai"
                details.update(info)
            except AIUnavailable:
                cat = intake.keyword_category(heard)
                clear, how = cat is not None, "keywords" if cat else "none"
        out.update(category=cat, clear=clear, how=how)
        details.update(category=cat, how=how)
    _audit(user_id, ip, details)
    return out


def _audit(user_id: uuid.UUID, ip: str | None, details: dict) -> None:
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        audit.record(db, user, "intake.voice", "user", user.id, details, ip)
        db.commit()
    finally:
        db.close()


@router.post("/voice")
async def voice(request: Request, file: UploadFile = File(...), purpose: str = Form("language"),
                language: str | None = Form(None), user: User = Depends(content_user)):
    """purpose "language": returns {language, how, heard}; purpose "matter": returns {category, clear, how, heard}.

    language (optional): the complainant's language if already chosen; for "matter" the speech is then
    transcribed in that language."""
    if purpose not in ("language", "matter"):
        raise HTTPException(422, "purpose must be 'language' or 'matter'")
    try:
        wav = await read_limited(file, get_settings().max_utterance_bytes)
    except InvalidAudio as e:
        raise HTTPException(422, str(e)) from e
    return await run_in_threadpool(_run, user.id, wav, purpose, (language or "").strip() or None, client_ip(request))
