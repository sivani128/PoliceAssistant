import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.core.rbac import client_ip, content_user
from app.db.session import get_db
from app.models import User
from app.schemas import TranslationEdit, TranslationOut, TranslationVerify
from app.services import audit
from app.services import complaint_service as svc
from app.services.ai.llm_base import get_llm_provider

router = APIRouter(prefix="/complaints/{cid}/translations", tags=["translations"])


@router.get("", response_model=list[TranslationOut])
def list_translations(cid: uuid.UUID, user: User = Depends(content_user), db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid)
    out = []
    for lang in ("hi", "en"):
        t = svc.get_translation(db, c, lang)
        if t:
            out.append(svc.translation_dict(c, t))
    return out


@router.get("/{lang}", response_model=TranslationOut)
def get_translation(cid: uuid.UUID, lang: str, user: User = Depends(content_user), db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid)
    t = svc.get_translation(db, c, lang)
    if not t:
        raise NotFound("No translation yet")
    return svc.translation_dict(c, t)


@router.post("/{lang}", response_model=TranslationOut)
def generate(cid: uuid.UUID, lang: str, request: Request, user: User = Depends(content_user),
             db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    t = svc.generate_translation(db, c, lang, get_llm_provider())
    audit.record(db, user, "translation.ai_generate", "complaint", c.id,
                 {"language": lang, "flags": len(t.flags), "model": t.model_info}, client_ip(request))
    return svc.translation_dict(c, t)


@router.put("/{lang}", response_model=TranslationOut)
def edit(cid: uuid.UUID, lang: str, body: TranslationEdit, request: Request, user: User = Depends(content_user),
         db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    t = svc.edit_translation(db, c, lang, body.text)
    audit.record(db, user, "translation.officer_edit", "complaint", c.id, {"language": lang}, client_ip(request))
    return svc.translation_dict(c, t)


@router.post("/{lang}/verify", response_model=TranslationOut)
def verify(cid: uuid.UUID, lang: str, body: TranslationVerify, request: Request, user: User = Depends(content_user),
           db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    t = svc.verify_translation(db, c, lang, user, body.acknowledge_flags)
    audit.record(db, user, "translation.verify", "complaint", c.id,
                 {"language": lang, "acknowledged_flags": body.acknowledge_flags}, client_ip(request))
    return svc.translation_dict(c, t)
