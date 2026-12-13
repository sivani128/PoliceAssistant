import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.rbac import content_user
from app.db.session import get_db
from app.models import User
from app.services import complaint_service as svc
from app.services import audit
from app.services.ai import storyboard
from app.services.ai import translation as tr
from app.core.rbac import client_ip
from fastapi import Request
from app.services.ai.llm_base import get_llm_provider

router = APIRouter(prefix="/complaints/{cid}", tags=["story"])


@router.post("/storyboard")
def story_board(cid: uuid.UUID, user: User = Depends(content_user), db: Session = Depends(get_db)):
    """Who / What / When / Where / How / Witnesses from the conversation so far (nothing is saved)."""
    c = svc.get_for_user(db, user, cid)
    t = svc.turns(db, c)
    try:
        return {"slots": storyboard.build(get_llm_provider(light=True), t, c.narration_language)}
    except Exception:  # noqa: BLE001 - small model busy (rate limit): the larger model
        return {"slots": storyboard.build(get_llm_provider(), t, c.narration_language)}


class WhoIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    before: list[str] = Field(default_factory=list, max_length=5)


@router.post("/who-spoke")
def who_spoke(cid: uuid.UUID, body: WhoIn, user: User = Depends(content_user), db: Session = Depends(get_db)):
    """Who most likely said one utterance (officer / complainant / someone else), for the voice lanes."""
    svc.get_for_user(db, user, cid)
    return storyboard.who_spoke(get_llm_provider(light=True), body.text, [b[:1000] for b in body.before])


@router.post("/statement/english")
def statement_in_english(cid: uuid.UUID, request: Request, user: User = Depends(content_user), db: Session = Depends(get_db)):
    """English check copy of each statement paragraph, so the officer can verify the details. Nothing is saved; the
    statement itself stays in the language chosen for it."""
    c = svc.get_for_user(db, user, cid)
    cur = svc.latest_draft(db, c)
    blocks = [b for b in (cur[1].get("blocks", []) if cur else []) if b.get("status") != "removed"]
    turns = [{"id": b["id"], "speaker": "statement", "text": b["text"]} for b in blocks]
    out, info = tr.turns_to_english(get_llm_provider(light=True), turns, c.narration_language,
                                    backup=get_llm_provider())
    audit.record(db, user, "statement.english", "complaint", c.id, {"paragraphs": len(turns), "model": info.get("model")},
                 client_ip(request))
    db.commit()
    return {"source_language": c.narration_language, "blocks": out}
