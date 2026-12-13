import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.rbac import client_ip, content_user
from app.db.session import get_db
from app.models import User
from app.services import audit
from app.services import complaint_service as svc
from app.services.ai import translation as tr
from app.services.ai.llm_base import get_llm_provider

router = APIRouter(prefix="/complaints/{cid}/conversation", tags=["conversation"])


@router.post("/english")
def conversation_in_english(cid: uuid.UUID, request: Request, user: User = Depends(content_user),
                            db: Session = Depends(get_db)):
    """English reading copy of the full conversation (for reference only; nothing is saved, the statement and the
    original transcript are unchanged)."""
    c = svc.get_for_user(db, user, cid)
    segs = svc.list_segments(db, c)
    turns = [{"id": s["id"], "speaker": s["speaker"], "text": s["text"]} for s in segs]
    out, info = tr.turns_to_english(get_llm_provider(light=True), turns, c.narration_language,
                                    backup=get_llm_provider())
    audit.record(db, user, "conversation.english", "complaint", c.id,
                 {"turns": len(turns), "model": info.get("model")}, client_ip(request))
    db.commit()
    return {"source_language": c.narration_language, "turns": out}
