import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.rbac import client_ip, content_user
from app.db.session import get_db
from app.models import ComplaintStatus, DraftVersion, User
from app.schemas import (RegistrationIn, Complainant, ComplaintCreate, ComplaintDetail, ComplaintSummary, ConsistencyOut, DeleteIn,
                         DraftOut, DraftSave, FinalizeIn, LanguageIn, SegmentEdit, SpeakerEdit, PurgeIn, ReadbackOut, Segment, SegmentIn, VersionSummary)
from app.services import audit
from app.services import complaint_service as svc
from app.services.ai import drafting
from app.services.ai.llm_base import get_llm_provider

router = APIRouter(prefix="/complaints", tags=["complaints"])


def draft_out(v: DraftVersion, content: dict) -> DraftOut:
    return DraftOut(version=v.version, source=v.source, created_at=v.created_at, content=content,
                    readiness=drafting.readiness(content), model_info=v.model_info)


def detail(db: Session, c) -> ComplaintDetail:
    purged = c.status in (ComplaintStatus.purged, ComplaintStatus.deleted)
    cur = None if purged else svc.latest_draft(db, c)
    return ComplaintDetail(
        **ComplaintSummary.model_validate(c).model_dump(),
        complainant=Complainant(**svc.get_complainant(c)),
        segments=[] if purged else svc.list_segments(db, c),
        draft=draft_out(*cur) if cur else None,
        final_text=svc.final_text(c), final_text_sha256=c.final_text_sha256,
        readback_confirmed_at=c.readback_confirmed_at, purged_at=c.purged_at,
        stt_note=("Automatic transcription for Odia is limited in this version. Please check every segment "
                  "carefully or type corrections.") if c.narration_language == "or" else None,
    )


@router.get("", response_model=list[ComplaintSummary])
def list_complaints(status: ComplaintStatus | None = None, user: User = Depends(content_user),
                    db: Session = Depends(get_db)):
    return svc.list_for_user(db, user, status)


@router.post("", response_model=ComplaintDetail, status_code=201)
def create_complaint(body: ComplaintCreate, request: Request, user: User = Depends(content_user),
                     db: Session = Depends(get_db)):
    c = svc.create(db, user, body.narration_language, body.incident_category)
    audit.record(db, user, "complaint.create", "complaint", c.id,
                 {"reference_no": c.reference_no, "language": c.narration_language}, client_ip(request))
    return detail(db, c)


@router.get("/{cid}", response_model=ComplaintDetail)
def get_complaint(cid: uuid.UUID, request: Request, user: User = Depends(content_user), db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid)
    audit.record(db, user, "complaint.view", "complaint", c.id, {}, client_ip(request))
    return detail(db, c)


@router.patch("/{cid}/registration", response_model=ComplaintDetail)
def patch_registration(cid: uuid.UUID, body: RegistrationIn, request: Request, user: User = Depends(content_user),
                       db: Session = Depends(get_db)):
    """Type of matter. (Place and time of registration are set at the start and cannot be changed.)"""
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    fields = body.model_dump(include=body.model_fields_set)
    svc.update_registration(c, fields)
    audit.record(db, user, "complaint.registration", "complaint", c.id, {"fields": sorted(fields)}, client_ip(request))
    return detail(db, c)


@router.patch("/{cid}/language", response_model=ComplaintDetail)
def change_language(cid: uuid.UUID, body: LanguageIn, request: Request, user: User = Depends(content_user),
                    db: Session = Depends(get_db)):
    """Change the language the statement is written in (before finalization)."""
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    result = svc.change_language(db, c, user, body.narration_language, get_llm_provider())
    audit.record(db, user, "complaint.change_language", "complaint", c.id, result, client_ip(request))
    return detail(db, c)


@router.put("/{cid}/complainant", response_model=Complainant)
def put_complainant(cid: uuid.UUID, body: Complainant, request: Request, user: User = Depends(content_user),
                    db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    svc.set_complainant(db, c, body.model_dump())
    audit.record(db, user, "complainant.update", "complaint", c.id, {}, client_ip(request))
    return body


@router.post("/{cid}/complainant/from-conversation")
def complainant_from_conversation(cid: uuid.UUID, request: Request, user: User = Depends(content_user),
                                  db: Session = Depends(get_db)):
    """Basic-details step: fill EMPTY complainant fields from what was said so far (verified quotes, small model).
    What the officer typed is never overwritten; filled fields are marked for the officer to check."""
    from app.services.ai import drafting
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    svc.require_editable(c)
    t = svc.turns(db, c)
    suggestions = None
    for light in (True, False):              # small model first; if it is busy (rate limit), the larger model
        try:
            suggestions = drafting.extract_details(get_llm_provider(light=light), t)
            break
        except Exception:  # noqa: BLE001
            continue
    if not suggestions:
        suggestions = drafting.details_by_rules(t)   # no AI: name, age and phone from plain phrases
    filled = svc.prefill_complainant(c, suggestions)
    if filled:
        audit.record(db, user, "complainant.prefill", "complaint", c.id, {"fields": filled}, client_ip(request))
    db.commit()
    return {"complainant": svc.get_complainant(c), "filled": filled}


# ---------------------------------------------------------------- transcript
@router.post("/{cid}/segments", response_model=Segment, status_code=201)
def add_typed_segment(cid: uuid.UUID, body: SegmentIn, request: Request, user: User = Depends(content_user),
                      db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    lang = body.language or c.narration_language
    svc.vote_language(c, lang, body.text)
    text, flags = svc.convert_to_narration_language(c, body.text, lang, get_llm_provider())
    seg = svc.add_segment(db, c, text, source="typed", speaker=body.speaker, spoken_language=lang,
                          spoken_text=body.text, flags=flags)
    audit.record(db, user, "segment.add_typed", "complaint", c.id,
                 {"seq": seg["seq"], "speaker": body.speaker, "converted": lang != c.narration_language},
                 client_ip(request))
    return {**seg, "detected_language": c.detected_language} if c.language_auto else seg


@router.patch("/{cid}/segments/{sid}", response_model=Segment)
def edit_segment(cid: uuid.UUID, sid: uuid.UUID, body: SegmentEdit, request: Request,
                 user: User = Depends(content_user), db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    seg = svc.update_segment(db, c, sid, body.text)
    audit.record(db, user, "segment.edit", "complaint", c.id, {"segment_id": str(sid)}, client_ip(request))
    return seg


@router.patch("/{cid}/segments/{sid}/speaker", response_model=Segment)
def switch_speaker(cid: uuid.UUID, sid: uuid.UUID, body: SpeakerEdit, request: Request,
                   user: User = Depends(content_user), db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    seg = svc.set_segment_speaker(db, c, sid, body.speaker)
    audit.record(db, user, "segment.set_speaker", "complaint", c.id, {"segment_id": str(sid), "speaker": body.speaker},
                 client_ip(request))
    return seg


@router.delete("/{cid}/segments/{sid}", status_code=204)
def remove_segment(cid: uuid.UUID, sid: uuid.UUID, request: Request, user: User = Depends(content_user),
                   db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    svc.delete_segment(db, c, sid)
    audit.record(db, user, "segment.delete", "complaint", c.id, {"segment_id": str(sid)}, client_ip(request))


# ---------------------------------------------------------------- drafts
@router.post("/{cid}/draft/generate", response_model=DraftOut)
def generate(cid: uuid.UUID, request: Request, user: User = Depends(content_user), db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    settled = svc.settle_language(db, c, get_llm_provider())    # no language screen: pick the language spoken most
    if settled:
        audit.record(db, user, "complaint.language_detected", "complaint", c.id, settled, client_ip(request))
    v, content = svc.generate_draft(db, c, user, get_llm_provider())
    blocking = sum(1 for b in content["blocks"] for f in b["flags"] if f["severity"] == "blocking")
    audit.record(db, user, "draft.ai_generate", "complaint", c.id,
                 {"version": v.version, "blocks": len(content["blocks"]), "blocking_flags": blocking,
                  "model": v.model_info}, client_ip(request))
    return draft_out(v, content)


@router.put("/{cid}/draft", response_model=DraftOut)
def save_draft(cid: uuid.UUID, body: DraftSave, request: Request, user: User = Depends(content_user),
               db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    v, content = svc.save_officer_edit(db, c, user, [b.model_dump() for b in body.blocks],
                                       [m.model_dump() for m in body.missing_fields], body.base_version,
                                       {a.id: a.status for a in body.consistency_alerts},
                                       {o.id: o.status for o in body.other_speakers})
    acks = sum(1 for b in content["blocks"] for f in b["flags"] if f.get("acknowledged"))
    approved = sum(1 for b in content["blocks"] if b["status"] == "approved")
    audit.record(db, user, "draft.officer_save", "complaint", c.id,
                 {"version": v.version, "approved_blocks": approved, "acknowledged_flags": acks}, client_ip(request))
    return draft_out(v, content)


@router.post("/{cid}/draft/incorporate", response_model=DraftOut)
def incorporate(cid: uuid.UUID, request: Request, as_addition: bool = False, user: User = Depends(content_user),
                db: Session = Depends(get_db)):
    """Convert newly recorded speech into statement paragraphs (questions left out). Existing paragraphs are not
    changed. as_addition=true: paragraphs are a proposal the officer submits or discards."""
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    v, content = svc.incorporate_answers(db, c, user, get_llm_provider(), as_addition)
    audit.record(db, user, "draft.ai_incorporate", "complaint", c.id,
                 {"version": v.version, "model": v.model_info}, client_ip(request))
    return draft_out(v, content)


@router.post("/{cid}/consistency", response_model=ConsistencyOut)
def check_consistency(cid: uuid.UUID, request: Request, user: User = Depends(content_user),
                      db: Session = Depends(get_db)):
    """Look for places where the complainant's own statements differ. Alerts only; never decides."""
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    alerts, v, content = svc.run_consistency(db, c, user, get_llm_provider(light=True))   # keeps the statement model free
    audit.record(db, user, "complaint.consistency_check", "complaint", c.id,
                 {"alerts": len(alerts), "open": sum(1 for a in alerts if a["status"] == "open")}, client_ip(request))
    return ConsistencyOut(alerts=alerts, draft=draft_out(v, content) if v else None)


@router.get("/{cid}/draft/versions", response_model=list[VersionSummary])
def versions(cid: uuid.UUID, user: User = Depends(content_user), db: Session = Depends(get_db)):
    return svc.list_versions(db, svc.get_for_user(db, user, cid))


@router.get("/{cid}/draft/versions/{version}", response_model=DraftOut)
def version(cid: uuid.UUID, version: int, request: Request, user: User = Depends(content_user),
            db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid)
    audit.record(db, user, "draft.view_version", "complaint", c.id, {"version": version}, client_ip(request))
    return draft_out(*svc.get_version(db, c, version))


@router.post("/{cid}/draft/restore/{version}", response_model=DraftOut)
def restore(cid: uuid.UUID, version: int, request: Request, user: User = Depends(content_user),
            db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    v, content = svc.restore_version(db, c, user, version)
    audit.record(db, user, "draft.restore", "complaint", c.id, {"from": version, "version": v.version},
                 client_ip(request))
    return draft_out(v, content)


# ---------------------------------------------------------------- read-back / finalize / purge
@router.post("/{cid}/readback/start", response_model=ReadbackOut)
def readback(cid: uuid.UUID, request: Request, user: User = Depends(content_user), db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    text = svc.start_readback(db, c)
    audit.record(db, user, "complaint.readback_start", "complaint", c.id, {}, client_ip(request))
    return ReadbackOut(text=text, language=c.narration_language)


@router.post("/{cid}/finalize", response_model=ComplaintDetail)
def finalize(cid: uuid.UUID, body: FinalizeIn, request: Request, user: User = Depends(content_user),
             db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    svc.require_owner(user, c)
    svc.finalize(db, c, user, body.readback_confirmed, body.attestation)
    audit.record(db, user, "complaint.finalize", "complaint", c.id,
                 {"sha256": c.final_text_sha256, "readback_confirmed": True, "attested": True}, client_ip(request))
    return detail(db, c)


@router.post("/{cid}/purge", response_model=ComplaintDetail)
def purge(cid: uuid.UUID, body: PurgeIn, request: Request, user: User = Depends(content_user),
          db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    result = svc.purge_working_data(db, c, user, body.reason, body.confirm_reference_no)
    audit.record(db, user, "complaint.purge_working_data", "complaint", c.id, {**result, "reason": body.reason},
                 client_ip(request))
    return detail(db, c)


@router.post("/{cid}/delete", response_model=ComplaintSummary)
def delete_entry(cid: uuid.UUID, body: DeleteIn, request: Request, user: User = Depends(content_user),
                 db: Session = Depends(get_db)):
    c = svc.get_for_user(db, user, cid, lock=True)
    result = svc.delete_complaint(db, c, user, body.outcome, body.note, body.confirm_reference_no)
    audit.record(db, user, "complaint.delete", "complaint", c.id,
                 {**result, "reference_no": c.reference_no, "note_given": bool(body.note.strip())},
                 client_ip(request))
    return c
