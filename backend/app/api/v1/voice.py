"""Officer voice setup for automatic speaker detection (consent-based, deletable)."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.rbac import client_ip, content_user
from app.db.session import get_db
from app.models import OfficerVoiceprint, User
from app.services import audit, voiceprint

router = APIRouter(prefix="/me/voiceprint", tags=["voice"])


def _status(db: Session, user: User) -> dict:
    vp = db.get(OfficerVoiceprint, user.id)
    return {"available": voiceprint.available(), "enrolled": vp is not None,
            "created_at": vp.created_at.isoformat() if vp else None}


@router.get("")
def status(user: User = Depends(content_user), db: Session = Depends(get_db)):
    return _status(db, user)


@router.post("")
async def enrol(request: Request, file: UploadFile = File(...), consent: bool = Form(False),
                user: User = Depends(content_user), db: Session = Depends(get_db)):
    if not consent:
        raise HTTPException(422, "Your consent is required to store a voiceprint")
    data = await file.read(2_500_001)
    if len(data) > 2_500_000:
        raise HTTPException(422, "Recording too large")
    await run_in_threadpool(voiceprint.enrol, db, user, data)
    audit.record(db, user, "voiceprint.enrol", "user", user.id, {"model": voiceprint.MODEL_NAME, "consent": True},
                 client_ip(request))
    return _status(db, user)


@router.delete("")
def remove(request: Request, user: User = Depends(content_user), db: Session = Depends(get_db)):
    if voiceprint.delete(db, user.id):
        audit.record(db, user, "voiceprint.delete", "user", user.id, {}, client_ip(request))
    return _status(db, user)
