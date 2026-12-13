import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.rbac import content_user
from app.db.session import get_db
from app.models import User
from app.services import complaint_service as svc
from app.services.ai import storyboard
from app.services.ai.llm_base import get_llm_provider

router = APIRouter(prefix="/complaints/{cid}", tags=["story"])


@router.post("/storyboard")
def story_board(cid: uuid.UUID, user: User = Depends(content_user), db: Session = Depends(get_db)):
    """Who / What / When / Where / How / Witnesses from the conversation so far (nothing is saved)."""
    c = svc.get_for_user(db, user, cid)
    return {"slots": storyboard.build(get_llm_provider(light=True), svc.turns(db, c), c.narration_language)}


class WhoIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    before: list[str] = Field(default_factory=list, max_length=5)


@router.post("/who-spoke")
def who_spoke(cid: uuid.UUID, body: WhoIn, user: User = Depends(content_user), db: Session = Depends(get_db)):
    """Who most likely said one utterance (officer / complainant / someone else), for the voice lanes."""
    svc.get_for_user(db, user, cid)
    return storyboard.who_spoke(get_llm_provider(light=True), body.text, [b[:1000] for b in body.before])
