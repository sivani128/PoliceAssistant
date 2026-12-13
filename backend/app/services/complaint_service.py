"""Complaint lifecycle: ownership, encryption, gates, versions, translations, purge."""
from __future__ import annotations

import unicodedata

import hashlib
import uuid
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core import crypto
from app.core.config import get_settings
from app.core.errors import Conflict, Forbidden, NotFound, Unprocessable
from app.models import (Complaint, ComplaintOutcome, ComplaintStatus, DraftSource, DraftVersion, ReferenceCounter, Role, Station,
                        Translation, TranscriptSegment, User)
from app.services.ai import consistency, drafting
from app.services.ai import fact_guard as fg
from app.services.ai import translation as tr
from app.services.ai.llm_base import LLMProvider
from app.services.export.model import ExportDoc, ExportSection
from app.services.lexicon import INCIDENT_CATEGORY_LABELS, SUPPORTED_NARRATION_LANGUAGES, TRANSLATION_TARGETS

EDITABLE = {ComplaintStatus.recording, ComplaintStatus.review, ComplaintStatus.read_back}


@lru_cache
def key_provider() -> crypto.LocalKeyProvider:
    return crypto.LocalKeyProvider(get_settings().kek_base64)


def now() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ keys
def working_dek(c: Complaint) -> bytes:
    if c.wrapped_working_dek is None:
        raise crypto.CryptoShredded("Working data for this complaint has been deleted.")
    return key_provider().unwrap(c.wrapped_working_dek, f"{c.id}:working")


def final_dek(c: Complaint) -> bytes:
    if c.wrapped_final_dek is None:
        raise crypto.CryptoShredded("This complaint has been deleted.")
    return key_provider().unwrap(c.wrapped_final_dek, f"{c.id}:final")


# ------------------------------------------------------------------ access
def get_for_user(db: Session, user: User, complaint_id: uuid.UUID, lock: bool = False) -> Complaint:
    q = select(Complaint).where(Complaint.id == complaint_id)
    if lock:
        q = q.with_for_update()
    c = db.execute(q).scalar_one_or_none()
    if not c:
        raise NotFound("Complaint not found")
    if user.role == Role.officer and c.officer_id != user.id:
        raise Forbidden("Not your complaint")
    if user.role == Role.sho and c.station_id != user.station_id:
        raise Forbidden("Complaint belongs to another station")
    if user.role not in (Role.officer, Role.sho):
        raise Forbidden("Role cannot access complaint content")
    return c


def require_owner(user: User, c: Complaint) -> None:
    if c.officer_id != user.id:
        raise Forbidden("Only the recording officer can change this complaint")


def require_editable(c: Complaint) -> None:
    if c.status not in EDITABLE:
        raise Conflict(f"Complaint is {c.status.value}; working draft can no longer be changed")


def list_for_user(db: Session, user: User, status: ComplaintStatus | None = None, limit: int = 100) -> list[Complaint]:
    q = select(Complaint)
    if user.role == Role.officer:
        q = q.where(Complaint.officer_id == user.id)
    elif user.role == Role.sho:
        q = q.where(Complaint.station_id == user.station_id)
    else:
        raise Forbidden("Role cannot list complaints")
    if status:
        q = q.where(Complaint.status == status)
    else:
        q = q.where(Complaint.status != ComplaintStatus.deleted)   # deleted entries only via the "Deleted" filter
    return list(db.execute(q.order_by(Complaint.created_at.desc()).limit(limit)).scalars())


# ------------------------------------------------------------------ create
def _next_reference(db: Session, station: Station) -> str:
    year = now().year
    counter = db.execute(select(ReferenceCounter).where(ReferenceCounter.station_id == station.id,
                                                        ReferenceCounter.year == year).with_for_update()
                         ).scalar_one_or_none()
    if counter is None:
        counter = ReferenceCounter(station_id=station.id, year=year, last_value=0)
        db.add(counter)
    counter.last_value += 1
    db.flush()
    return f"{station.code}/{year}/{counter.last_value:06d}"


def create(db: Session, officer: User, language: str, category: str | None) -> Complaint:
    auto = language == "auto"
    if auto:
        language = "hi"          # provisional only; replaced by the language spoken most (settle_language)
    if language not in SUPPORTED_NARRATION_LANGUAGES:
        raise Unprocessable(f"Unsupported language '{language}'")
    if not officer.station_id:
        raise Unprocessable("Officer is not attached to a police station")
    station = db.get(Station, officer.station_id)
    cid = uuid.uuid4()
    kp = key_provider()
    c = Complaint(id=cid, reference_no=_next_reference(db, station), station_id=station.id, officer_id=officer.id,
                  narration_language=language, incident_category=category, language_auto=auto, language_votes={} if auto else None,
                  registered_place=f"{station.name}, {station.district}"[:300], registered_at=datetime.now(timezone.utc),
                  wrapped_working_dek=kp.wrap(crypto.new_dek(), f"{cid}:working"),
                  wrapped_final_dek=kp.wrap(crypto.new_dek(), f"{cid}:final"))
    db.add(c)
    db.flush()
    return c


def update_registration(c: Complaint, fields: dict) -> None:
    """Type of matter (set by the officer). The place and time of registration are fixed when the complaint is
    started and cannot be changed."""
    require_editable(c)
    if "incident_category" in fields:
        c.incident_category = fields["incident_category"] or None


# ------------------------------------------------------------------ complainant
def set_complainant(db: Session, c: Complaint, data: dict) -> None:
    require_editable(c)
    c.complainant_enc = crypto.encrypt_json(final_dek(c), data, f"{c.id}:complainant")


COMPLAINANT_FIELDS = ("name", "relation", "relative_name", "age", "gender", "address", "phone", "filing_for",
                      "victim_name", "victim_relation", "victim_age")
_FIELD_MAX = {"name": 200, "relative_name": 200, "victim_name": 200, "address": 600, "phone": 20, "age": 3,
              "victim_age": 3, "relation": 3, "filing_for": 5, "victim_relation": 20}


def prefill_complainant(c: Complaint, suggestions: list[dict]) -> list[str]:
    """Fill EMPTY complainant fields with details she said in the conversation (verified quotes).

    Never overwrites what the officer entered. Each prefilled field remembers its source quote so the UI
    can mark it "from conversation — please check" until the officer confirms or edits it.
    """
    if not suggestions:
        return []
    data = get_complainant(c)
    prefilled = dict(data.get("prefilled") or {})
    filled = []
    for sgg in suggestions:
        f = sgg.get("field")
        voice_guess = (f == "gender" and (prefilled.get(f) or {}).get("segment_id") == "voice"
                       and (prefilled.get(f) or {}).get("value") == data.get(f))   # the complainant's own words win
        if f in COMPLAINANT_FIELDS and (not str(data.get(f) or "").strip() or voice_guess):
            value = str(sgg["value"]).strip()
            if f in ("age", "victim_age"):
                digits = "".join(str(unicodedata.digit(ch)) for ch in value if ch.isdigit())[:3]
                if not digits or int(digits) > 120:
                    continue                       # not a usable age: leave the field for the officer
                value = digits
            value = value[:_FIELD_MAX.get(f, 600)]
            data[f] = value
            prefilled[f] = {"value": value, "quote": sgg.get("quote", ""), "segment_id": sgg.get("segment_id")}
            filled.append(f)
    if filled:
        data["prefilled"] = prefilled
        c.complainant_enc = crypto.encrypt_json(final_dek(c), data, f"{c.id}:complainant")
    return filled


def get_complainant(c: Complaint) -> dict:
    if not c.complainant_enc:
        return {}
    return crypto.decrypt_json(final_dek(c), c.complainant_enc, f"{c.id}:complainant")


# ------------------------------------------------------------------ transcript
def _seg_aad(c: Complaint, sid: uuid.UUID, kind: str) -> str:
    return f"{c.id}:segment:{sid}:{kind}"


def segment_dict(c: Complaint, s: TranscriptSegment, dek: bytes) -> dict:
    return {"id": str(s.id), "seq": s.seq, "language": s.language, "source": s.source,
            "speaker": s.speaker or "complainant", "spoken_language": s.spoken_language or s.language,
            "flags": s.flags or [],
            "text": crypto.decrypt(dek, s.text_enc, _seg_aad(c, s.id, "text")),
            "original_text": crypto.decrypt(dek, s.original_text_enc, _seg_aad(c, s.id, "orig")),
            "confidence": s.confidence, "duration_ms": s.duration_ms, "edited_by_officer": s.edited_by_officer,
            "created_at": s.created_at.isoformat()}


def list_segments(db: Session, c: Complaint) -> list[dict]:
    dek = working_dek(c)
    rows = db.execute(select(TranscriptSegment).where(TranscriptSegment.complaint_id == c.id)
                      .order_by(TranscriptSegment.seq)).scalars()
    return [segment_dict(c, s, dek) for s in rows]


def turns(db: Session, c: Complaint) -> list[dict]:
    """Ordered conversation turns for the AI: [{id, speaker, text, said_at}] (text is in the narration language).
    said_at (when it was recorded) lets the app turn "कल" / "2 दिन पहले" into a calendar date."""
    return [{"id": s["id"], "speaker": s["speaker"], "text": s["text"], "said_at": s.get("created_at")}
            for s in list_segments(db, c)]


def _has_arabic_script(text: str) -> bool:
    return any(0x0600 <= ord(ch) <= 0x06FF or 0x0750 <= ord(ch) <= 0x077F for ch in text)


def convert_to_narration_language(c: Complaint, text: str, spoken_language: str,
                                  provider: LLMProvider) -> tuple[str, list[dict]]:
    """Speech or typing in another language is converted into the complaint's language.

    The words as spoken are kept separately (original_text) so the officer can check the conversion.
    """
    if not spoken_language or spoken_language == c.narration_language or c.language_auto:
        return text, []                    # auto mode: kept as spoken until the language is settled
    try:
        converted, flags, _ = tr.translate(provider, text, spoken_language, c.narration_language)
        if converted and c.narration_language != "ur" and _has_arabic_script(converted):
            # Urdu-script words left in (Hindi and Urdu are one spoken language): convert once more
            again, flags2, _ = tr.translate(provider, converted, "mixed", c.narration_language)
            if again and not _has_arabic_script(again):
                converted, flags = again, flags2
        if converted:
            return converted, flags
    except Exception:
        pass
    names = SUPPORTED_NARRATION_LANGUAGES
    return text, [fg.Flag("NOT_CONVERTED", fg.BLOCKING,
                          f"Could not convert from {names.get(spoken_language, spoken_language)} to "
                          f"{names.get(c.narration_language)}. Please correct this turn.").to_dict()]


# Unicode script of each statement language (Hindi and Marathi share Devanagari).
_LANG_SCRIPT = {"hi": "deva", "mr": "deva", "bn": "beng", "pa": "guru", "gu": "gujr", "or": "orya", "ta": "taml",
                "te": "telu", "kn": "knda", "ml": "mlym", "en": "latn"}
_SCRIPT_RANGES = [("deva", 0x0900, 0x097F), ("beng", 0x0980, 0x09FF), ("guru", 0x0A00, 0x0A7F),
                  ("gujr", 0x0A80, 0x0AFF), ("orya", 0x0B00, 0x0B7F), ("taml", 0x0B80, 0x0BFF),
                  ("telu", 0x0C00, 0x0C7F), ("knda", 0x0C80, 0x0CFF), ("mlym", 0x0D00, 0x0D7F)]
_SCRIPT_LANG = {"deva": "hi", "beng": "bn", "guru": "pa", "gujr": "gu", "orya": "or", "taml": "ta", "telu": "te",
                "knda": "kn", "mlym": "ml", "latn": "en"}


def typed_language(text: str, statement_language: str) -> str | None:
    """Language of officer-typed text, by its main script; None when it is already in the statement's script.

    Latin letters count as English (typed Hinglish is converted the same way). Placeholders are ignored."""
    import re
    counts: dict[str, int] = {}
    for ch in re.sub(r"\[\[UNKNOWN:[A-Z_]+\]\]", " ", text):
        cp = ord(ch)
        script = "latn" if ("a" <= ch.lower() <= "z") else next(
            (name for name, lo, hi in _SCRIPT_RANGES if lo <= cp <= hi), None)
        if script:
            counts[script] = counts.get(script, 0) + 1
    if not counts:
        return None
    main = max(counts, key=counts.get)
    if main == _LANG_SCRIPT.get(statement_language):
        return None
    return _SCRIPT_LANG[main]


def convert_typed_blocks(c: Complaint, previous: dict, blocks: list[dict], provider: LLMProvider) -> list[dict]:
    """Paragraphs the officer typed or edited in another language are converted into the statement language."""
    prev_text = {b["id"]: b["text"] for b in previous.get("blocks", [])}
    out = []
    for b in blocks:
        text = str(b.get("text", "")).strip()
        if text and text != prev_text.get(b.get("id")):
            src = typed_language(text, c.narration_language)
            if src:
                converted, flags = convert_to_narration_language(c, text, src, provider)
                keep = [f for f in (b.get("flags") or []) if f.get("code") != "NOT_CONVERTED"]
                b = {**b, "text": converted, "flags": keep + flags}
        out.append(b)
    return out


def add_segment(db: Session, c: Complaint, text: str, source: str, confidence: float | None = None,
                duration_ms: int | None = None, speaker: str = "complainant", spoken_language: str | None = None,
                spoken_text: str | None = None, flags: list[dict] | None = None) -> dict:
    require_editable(c)
    text = text.strip()
    if not text:
        raise Unprocessable("Empty segment")
    speaker = speaker if speaker in ("complainant", "officer", "conversation") else "conversation"
    dek = working_dek(c)
    seq = (db.execute(select(func.max(TranscriptSegment.seq)).where(TranscriptSegment.complaint_id == c.id))
           .scalar() or 0) + 1
    sid = uuid.uuid4()
    s = TranscriptSegment(id=sid, complaint_id=c.id, seq=seq, language=c.narration_language, source=source,
                          speaker=speaker, spoken_language=spoken_language or c.narration_language,
                          flags=flags or [],
                          text_enc=crypto.encrypt(dek, text, _seg_aad(c, sid, "text")),
                          original_text_enc=crypto.encrypt(dek, (spoken_text or text).strip(), _seg_aad(c, sid, "orig")),
                          confidence=confidence, duration_ms=duration_ms)
    db.add(s)
    _touch_for_edit(c)
    db.flush()
    return segment_dict(c, s, dek)


def append_to_segment(db: Session, c: Complaint, sid: uuid.UUID, text: str, confidence: float | None,
                      duration_ms: int | None, spoken_text: str | None = None, spoken_language: str | None = None,
                      flags: list[dict] | None = None) -> dict:
    """Append newly transcribed speech to the current recording's transcript.

    One Start→Stop recording produces ONE transcript entry. Utterances are still transcribed
    as the person pauses (so text appears live), but they are joined into the same entry.
    """
    require_editable(c)
    s = _get_segment(db, c, sid)
    dek = working_dek(c)
    text = text.strip()
    cur = crypto.decrypt(dek, s.text_enc, _seg_aad(c, s.id, "text"))
    orig = crypto.decrypt(dek, s.original_text_enc, _seg_aad(c, s.id, "orig"))
    s.text_enc = crypto.encrypt(dek, f"{cur} {text}".strip(), _seg_aad(c, s.id, "text"))
    s.original_text_enc = crypto.encrypt(dek, f"{orig} {(spoken_text or text).strip()}".strip(),
                                         _seg_aad(c, s.id, "orig"))
    if spoken_language and spoken_language != s.spoken_language:
        s.spoken_language = "mixed"
    if flags:
        have = {f.get("code") for f in (s.flags or [])}
        s.flags = (s.flags or []) + [f for f in flags if f.get("code") != "SPEAKER_UNSURE" or f["code"] not in have]
    if confidence is not None:
        s.confidence = confidence if s.confidence is None else min(s.confidence, confidence)
    s.duration_ms = (s.duration_ms or 0) + (duration_ms or 0)
    _touch_for_edit(c)
    db.flush()
    return segment_dict(c, s, dek)


def _get_segment(db: Session, c: Complaint, sid: uuid.UUID) -> TranscriptSegment:
    s = db.get(TranscriptSegment, sid)
    if not s or s.complaint_id != c.id:
        raise NotFound("Segment not found")
    return s


def update_segment(db: Session, c: Complaint, sid: uuid.UUID, text: str) -> dict:
    require_editable(c)
    s = _get_segment(db, c, sid)
    dek = working_dek(c)
    s.text_enc = crypto.encrypt(dek, text.strip(), _seg_aad(c, s.id, "text"))
    s.edited_by_officer = True
    s.flags = []        # officer corrected the converted text and takes responsibility for it
    _touch_for_edit(c)
    db.flush()
    return segment_dict(c, s, dek)


def set_segment_speaker(db: Session, c: Complaint, sid: uuid.UUID, speaker: str) -> dict:
    """Officer fixes who said a turn (automatic detection can be unsure on short replies)."""
    require_editable(c)
    if speaker not in ("complainant", "officer"):
        raise Unprocessable("speaker must be complainant or officer")
    s = _get_segment(db, c, sid)
    s.speaker = speaker
    s.flags = [f for f in (s.flags or []) if f.get("code") != "SPEAKER_UNSURE"]
    _touch_for_edit(c)
    db.flush()
    return segment_dict(c, s, working_dek(c))


def delete_segment(db: Session, c: Complaint, sid: uuid.UUID) -> None:
    require_editable(c)
    db.delete(_get_segment(db, c, sid))
    _touch_for_edit(c)


def _touch_for_edit(c: Complaint) -> None:
    """Any change after read-back started sends the complaint back to review."""
    if c.status == ComplaintStatus.read_back:
        c.status = ComplaintStatus.review
        c.readback_confirmed_at = None
        c.readback_confirmed_by = None


# ------------------------------------------------------------------ drafts
def latest_draft(db: Session, c: Complaint) -> tuple[DraftVersion, dict] | None:
    v = db.execute(select(DraftVersion).where(DraftVersion.complaint_id == c.id)
                   .order_by(DraftVersion.version.desc()).limit(1)).scalar_one_or_none()
    if not v:
        return None
    return v, crypto.decrypt_json(working_dek(c), v.content_enc, f"{c.id}:draft:{v.version}")


def get_version(db: Session, c: Complaint, version: int) -> tuple[DraftVersion, dict]:
    v = db.execute(select(DraftVersion).where(DraftVersion.complaint_id == c.id, DraftVersion.version == version)
                   ).scalar_one_or_none()
    if not v:
        raise NotFound("Version not found")
    return v, crypto.decrypt_json(working_dek(c), v.content_enc, f"{c.id}:draft:{v.version}")


def list_versions(db: Session, c: Complaint) -> list[DraftVersion]:
    return list(db.execute(select(DraftVersion).where(DraftVersion.complaint_id == c.id)
                           .order_by(DraftVersion.version.desc())).scalars())


def _save_version(db: Session, c: Complaint, content: dict, source: DraftSource, author: User,
                  model_info: dict | None = None) -> DraftVersion:
    last = db.execute(select(func.max(DraftVersion.version)).where(DraftVersion.complaint_id == c.id)).scalar() or 0
    ver = last + 1
    v = DraftVersion(complaint_id=c.id, version=ver, source=source, author_id=author.id, model_info=model_info,
                     content_enc=crypto.encrypt_json(working_dek(c), content, f"{c.id}:draft:{ver}"))
    db.add(v)
    db.flush()
    return v


def suggest_category(c: Complaint, t: list[dict]) -> None:
    """No type of matter chosen yet: pick one from what the complainant said (small model; keywords if the AI is
    busy). Only a reference label for the officer, shown on every page and changeable there; never a legal decision."""
    if c.incident_category:
        return
    from app.services import intake
    said = " ".join(x.get("text", "") for x in t if x.get("speaker") != "officer")[:4000]
    if not said.strip():
        return
    cat = None
    try:
        from app.services.ai.llm_base import get_llm_provider
        guess, clear, _ = intake.ai_category(get_llm_provider(light=True), said)
        cat = guess if clear else None
    except Exception:
        cat = None
    c.incident_category = cat or intake.keyword_category(said)


def generate_draft(db: Session, c: Complaint, user: User, provider: LLMProvider) -> tuple[DraftVersion, dict]:
    require_editable(c)
    t = turns(db, c)
    if not t:
        raise Conflict("Record or type the narration before generating a draft")
    suggest_category(c, t)
    try:
        content, info = drafting.generate_draft(provider, c.narration_language, t, c.incident_category)
    except drafting.DraftError as e:
        raise Unprocessable(str(e))
    prev = latest_draft(db, c)
    content["consistency_alerts"] = _consistency(provider, c, t, prev[1].get("consistency_alerts", []) if prev else [],
                                                 content)
    content = drafting.recheck(content, t)
    prefill_complainant(c, content.get("complainant_suggestions", []))
    source = DraftSource.ai_regenerated if prev else DraftSource.ai_generated
    v = _save_version(db, c, content, source, user, info)
    c.status = ComplaintStatus.review
    _touch_for_edit(c)
    return v, content


def save_officer_edit(db: Session, c: Complaint, user: User, blocks: list[dict], missing: list[dict],
                      base_version: int, alert_statuses: dict[str, str] | None = None,
                      speaker_statuses: dict[str, str] | None = None) -> tuple[DraftVersion, dict]:
    require_editable(c)
    cur = latest_draft(db, c)
    if not cur:
        raise Conflict("No draft to edit")
    v, prev = cur
    if v.version != base_version:
        raise Conflict("The draft was changed elsewhere. Reload before saving.",
                       {"latest_version": v.version})
    from app.services.ai.llm_base import get_llm_provider
    blocks = convert_typed_blocks(c, prev, blocks, get_llm_provider())
    content = drafting.apply_officer_edits(prev, blocks, missing, turns(db, c), alert_statuses, speaker_statuses)
    prev_status = {b["id"]: b["status"] for b in prev.get("blocks", [])}
    not_ready = []
    for i, b in enumerate(content["blocks"]):
        if b["status"] == "approved" and not fg.block_is_ready(b):
            if prev_status.get(b["id"]) == "approved":
                b["status"] = "pending"     # new checks appeared (e.g. transcript corrected): re-approval needed
            else:
                not_ready.append(i + 1)
    if not_ready:
        raise Unprocessable("Some approved paragraphs still have unresolved checks or placeholders",
                            {"paragraphs": not_ready})
    nv = _save_version(db, c, content, DraftSource.officer_edit, user)
    _touch_for_edit(c)
    return nv, content


def restore_version(db: Session, c: Complaint, user: User, version: int) -> tuple[DraftVersion, dict]:
    require_editable(c)
    _, content = get_version(db, c, version)
    for b in content.get("blocks", []):
        if b.get("status") == "approved":
            b["status"] = "pending"       # restored text must be re-approved
    content = drafting.recheck(content, turns(db, c))
    nv = _save_version(db, c, content, DraftSource.restore, user, {"restored_from": version})
    _touch_for_edit(c)
    return nv, content


def _consistency(provider: LLMProvider, c: Complaint, t: list[dict], previous: list[dict],
                 content: dict | None = None) -> list[dict]:
    """AI check (small model, so it never competes with the statement for the main model's quota) plus rule-based
    name checks that always run. A failed AI check never blocks the officer; it is re-run later."""
    from app.services.ai.llm_base import get_llm_provider
    try:
        alerts, _ = consistency.check(get_llm_provider(light=True), c.narration_language, t)
    except Exception:
        alerts = []
    if content:
        seen = {a["id"] for a in alerts}
        for a in consistency.name_conflicts(content.get("people", []), t) + \
                consistency.own_name_conflicts(content.get("complainant_suggestions", []), t):
            if a["id"] not in seen:
                alerts.append(a)
                seen.add(a["id"])
    return consistency.merge(alerts, previous) if (alerts or not previous) else previous


def run_consistency(db: Session, c: Complaint, user: User, provider: LLMProvider) -> tuple[list[dict], DraftVersion | None, dict | None]:
    """Check the complainant's statements for differences. Saves into the draft if one exists."""
    t = turns(db, c)
    cur = latest_draft(db, c)
    previous = cur[1].get("consistency_alerts", []) if cur else []
    alerts = _consistency(provider, c, t, previous, cur[1] if cur else None)
    if not cur or c.status not in EDITABLE:
        return alerts, None, None
    if alerts == previous:
        return alerts, cur[0], cur[1]
    content = drafting.recheck({**cur[1], "consistency_alerts": alerts}, t)
    v = _save_version(db, c, content, DraftSource.ai_check, user, {"consistency_check": True})
    _touch_for_edit(c)
    return alerts, v, content


def incorporate_answers(db: Session, c: Complaint, user: User, provider: LLMProvider,
                        as_addition: bool = False) -> tuple[DraftVersion, dict]:
    """Add paragraphs for follow-up questions/answers, keeping every existing paragraph as it is."""
    require_editable(c)
    cur = latest_draft(db, c)
    if not cur:
        raise Conflict("Create the draft first")
    v, content = cur
    t = turns(db, c)
    try:
        new, info = drafting.incorporate(provider, c.narration_language, t, content, v.version + 1, as_addition,
                                         c.incident_category)
    except drafting.DraftError as e:
        raise Unprocessable(str(e))
    new["consistency_alerts"] = _consistency(provider, c, t, content.get("consistency_alerts", []), new)
    new = drafting.recheck(new, t)
    prefill_complainant(c, new.get("complainant_suggestions", []))
    nv = _save_version(db, c, new, DraftSource.ai_incorporated, user, info)
    _touch_for_edit(c)
    return nv, new


def change_language(db: Session, c: Complaint, user: User, new_lang: str, provider: LLMProvider) -> dict:
    """Officer changes the statement language. Everything heard is converted into it (from the words as
    spoken where possible) and an existing statement is re-created in the new language."""
    require_editable(c)
    if new_lang not in SUPPORTED_NARRATION_LANGUAGES:
        raise Unprocessable(f"Unsupported language '{new_lang}'")
    if c.language_auto:                      # the officer chose: convert everything heard into that language
        c.language_votes = {new_lang: 1}
        res = settle_language(db, c, provider)
        _touch_for_edit(c)
        return {"converted_segments": res["converted_segments"], "statement_recreated": False, "to": new_lang}
    old = c.narration_language
    if new_lang == old:
        return {"converted_segments": 0, "statement_recreated": False}
    dek = working_dek(c)
    rows = list(db.execute(select(TranscriptSegment).where(TranscriptSegment.complaint_id == c.id)
                           .order_by(TranscriptSegment.seq)).scalars())
    c.narration_language = new_lang
    for sg in rows:
        current = crypto.decrypt(dek, sg.text_enc, _seg_aad(c, sg.id, "text"))
        spoken = crypto.decrypt(dek, sg.original_text_enc, _seg_aad(c, sg.id, "orig"))
        if not sg.edited_by_officer and sg.spoken_language in SUPPORTED_NARRATION_LANGUAGES:
            src_text, src_lang = spoken, sg.spoken_language      # convert from the words actually spoken
        else:
            src_text, src_lang = current, old                    # officer-corrected or mixed: use current text
        text, flags = convert_to_narration_language(c, src_text, src_lang, provider)
        sg.text_enc = crypto.encrypt(dek, text, _seg_aad(c, sg.id, "text"))
        sg.language = new_lang
        sg.flags = [f for f in (sg.flags or []) if f.get("code") == "SPEAKER_UNSURE"] + flags
    _touch_for_edit(c)
    db.flush()
    recreated = False
    if latest_draft(db, c) and rows:
        generate_draft(db, c, user, provider)
        recreated = True
    return {"converted_segments": len(rows), "statement_recreated": recreated, "from": old, "to": new_lang}


def vote_language(c: Complaint, language: str | None, text: str) -> None:
    """Auto mode: count how much was said in each language (one utterance or typed entry at a time)."""
    if not c.language_auto or not language or language not in SUPPORTED_NARRATION_LANGUAGES or not text:
        return
    votes = dict(c.language_votes or {})
    votes[language] = votes.get(language, 0) + len(text.strip())
    c.language_votes = votes                      # new dict so the change is saved


def settle_language(db: Session, c: Complaint, provider: LLMProvider) -> dict | None:
    """Auto mode, when the statement is first prepared: the statement language becomes the language spoken most
    (the complainant usually talks far more than the officer). Entries said in another language, or in a mix, are
    converted into it from the words as spoken. Afterwards the language is fixed (the officer can still change it)."""
    if not c.language_auto:
        return None
    votes = {k: v for k, v in (c.language_votes or {}).items() if not k.startswith("_")}
    lang = max(votes, key=votes.get) if votes else c.narration_language
    c.language_auto = False
    c.narration_language = lang
    dek = working_dek(c)
    rows = list(db.execute(select(TranscriptSegment).where(TranscriptSegment.complaint_id == c.id)
                           .order_by(TranscriptSegment.seq)).scalars())
    converted = 0
    for sg in rows:
        if sg.spoken_language == lang:
            sg.language = lang
            continue
        spoken = crypto.decrypt(dek, sg.original_text_enc, _seg_aad(c, sg.id, "orig"))
        text, flags = convert_to_narration_language(c, spoken, sg.spoken_language or "mixed", provider)
        sg.text_enc = crypto.encrypt(dek, text, _seg_aad(c, sg.id, "text"))
        sg.language = lang
        sg.flags = [f for f in (sg.flags or []) if f.get("code") in ("SPEAKER_UNSURE", "WRONG_SCRIPT")] + flags
        converted += 1
    db.flush()
    return {"language": lang, "votes": votes, "converted_segments": converted}


# ------------------------------------------------------------------ read-back & finalize
def start_readback(db: Session, c: Complaint) -> str:
    if c.status != ComplaintStatus.review:
        raise Conflict(f"Complaint must be in review (is {c.status.value})")
    cur = latest_draft(db, c)
    if not cur:
        raise Conflict("No draft")
    problems = drafting.readiness(cur[1])
    for sgm in list_segments(db, c):
        if any(f.get("severity") == fg.BLOCKING for f in sgm["flags"]):
            problems.append(f"Transcript turn #{sgm['seq']}: the language conversion needs checking or correcting.")
    if not get_complainant(c).get("name"):
        problems.append("Complainant name is not entered.")
    if problems:
        raise Conflict("Draft is not ready for read-back", problems)
    c.status = ComplaintStatus.read_back
    return drafting.compose_final_text(cur[1])


def finalize(db: Session, c: Complaint, user: User, readback_confirmed: bool, attestation: bool) -> None:
    if c.status != ComplaintStatus.read_back:
        raise Conflict("Read the complaint back to the complainant first")
    if not (readback_confirmed and attestation):
        raise Unprocessable("Read-back confirmation and officer attestation are both required")
    _, content = latest_draft(db, c)
    text = drafting.compose_final_text(content)
    ts = now()
    c.final_text_enc = crypto.encrypt(final_dek(c), text, f"{c.id}:final")
    c.final_text_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
    c.readback_confirmed_at, c.readback_confirmed_by = ts, user.id
    c.finalized_at, c.finalized_by = ts, user.id
    c.status = ComplaintStatus.finalized


def final_text(c: Complaint) -> str | None:
    if not c.final_text_enc:
        return None
    return crypto.decrypt(final_dek(c), c.final_text_enc, f"{c.id}:final")


# ------------------------------------------------------------------ translations
def _require_final(c: Complaint) -> str:
    if c.status not in (ComplaintStatus.finalized, ComplaintStatus.purged):
        raise Conflict("Translations are generated from the finalized complaint")
    return final_text(c)


def _target_ok(c: Complaint, lang: str) -> None:
    if lang not in TRANSLATION_TARGETS:
        raise Unprocessable("Translations are available in Hindi (hi) and English (en)")
    if lang == c.narration_language:
        raise Unprocessable("The original is already in this language")


def get_translation(db: Session, c: Complaint, lang: str) -> Translation | None:
    return db.execute(select(Translation).where(Translation.complaint_id == c.id, Translation.language == lang)
                      ).scalar_one_or_none()


def translation_dict(c: Complaint, t: Translation) -> dict:
    return {"language": t.language, "text": crypto.decrypt(final_dek(c), t.text_enc, f"{c.id}:translation:{t.language}"),
            "flags": t.flags, "edited_by_officer": t.edited_by_officer, "verified": t.verified_at is not None,
            "verified_at": t.verified_at.isoformat() if t.verified_at else None, "model_info": t.model_info}


def generate_translation(db: Session, c: Complaint, lang: str, provider: LLMProvider) -> Translation:
    _target_ok(c, lang)
    src = _require_final(c)
    text, flags, info = tr.translate(provider, src, c.narration_language, lang)
    t = get_translation(db, c, lang) or Translation(complaint_id=c.id, language=lang)
    t.text_enc = crypto.encrypt(final_dek(c), text, f"{c.id}:translation:{lang}")
    t.flags, t.model_info, t.edited_by_officer = flags, info, False
    t.verified_by = t.verified_at = None
    db.add(t)
    db.flush()
    return t


def edit_translation(db: Session, c: Complaint, lang: str, text: str) -> Translation:
    src = _require_final(c)
    t = get_translation(db, c, lang)
    if not t:
        raise NotFound("Generate the translation first")
    t.text_enc = crypto.encrypt(final_dek(c), text.strip(), f"{c.id}:translation:{lang}")
    t.flags = tr.recheck_translation(src, text)
    t.edited_by_officer = True
    t.verified_by = t.verified_at = None
    return t


def verify_translation(db: Session, c: Complaint, lang: str, user: User, acknowledge_flags: bool) -> Translation:
    _require_final(c)
    t = get_translation(db, c, lang)
    if not t:
        raise NotFound("Generate the translation first")
    blocking = [f for f in t.flags if f["severity"] == fg.BLOCKING]
    if blocking and not acknowledge_flags:
        raise Conflict("Review the translation checks before verifying", blocking)
    t.flags = [{**f, "acknowledged": True} if f["severity"] == fg.BLOCKING else f for f in t.flags]
    t.verified_by, t.verified_at = user.id, now()
    return t


# ------------------------------------------------------------------ export
def build_export(db: Session, c: Complaint, include_unverified: bool = False) -> ExportDoc:
    text = _require_final(c)
    officer = db.get(User, c.officer_id)
    station = db.get(Station, c.station_id)
    names = SUPPORTED_NARRATION_LANGUAGES
    sections = [ExportSection(c.narration_language, names[c.narration_language],
                              f"Original ({names[c.narration_language]})", text, True, True)]
    for lang in TRANSLATION_TARGETS:
        if lang == c.narration_language:
            continue
        t = get_translation(db, c, lang)
        if t and (t.verified_at or include_unverified):
            d = translation_dict(c, t)
            sections.append(ExportSection(lang, names[lang], f"{names[lang]} translation", d["text"],
                                          d["verified"], False))
    return ExportDoc(reference_no=c.reference_no, station_name=station.name, station_code=station.code,
                     district=station.district, state=station.state, officer_name=officer.full_name,
                     officer_rank=officer.rank, officer_badge=officer.badge_no, complainant=get_complainant(c),
                     narration_language=c.narration_language, created_at=c.created_at,
                     registered_place=c.registered_place, registered_at=c.registered_at or c.created_at,
                     category=INCIDENT_CATEGORY_LABELS.get(c.incident_category or "") or None,
                     readback_at=c.readback_confirmed_at, finalized_at=c.finalized_at, sha256=c.final_text_sha256,
                     sections=sections)


# ------------------------------------------------------------------ purge
def purge_working_data(db: Session, c: Complaint, user: User, reason: str, confirm_reference_no: str) -> dict:
    if c.status != ComplaintStatus.finalized:
        raise Conflict("Only finalized complaints can have their working draft deleted")
    if not (c.officer_id == user.id or (user.role == Role.sho and user.station_id == c.station_id)):
        raise Forbidden("Only the recording officer or the SHO can delete the working draft")
    if confirm_reference_no.strip() != c.reference_no:
        raise Unprocessable("Reference number confirmation does not match")
    if len(reason.strip()) < 5:
        raise Unprocessable("Please give a reason")
    n_seg = db.execute(delete(TranscriptSegment).where(TranscriptSegment.complaint_id == c.id)).rowcount
    n_ver = db.execute(delete(DraftVersion).where(DraftVersion.complaint_id == c.id)).rowcount
    c.wrapped_working_dek = None            # crypto-shred: backups of deleted rows are now undecryptable
    c.status = ComplaintStatus.purged
    c.purged_at, c.purged_by, c.purge_reason = now(), user.id, reason.strip()
    return {"segments_deleted": n_seg, "versions_deleted": n_ver, "working_key_destroyed": True}


# ------------------------------------------------------------------ full deletion
def delete_complaint(db: Session, c: Complaint, user: User, outcome: str, note: str,
                     confirm_reference_no: str) -> dict:
    """Delete an entry at any stage, recording the officer's outcome (converted / not converted to FIR).

    Destroys transcript, drafts, translations, complainant details and final text, and both
    encryption keys (crypto-shredding). Keeps a tombstone: reference no., status, outcome,
    who/when, and the SHA-256 of the final text if it was finalized.
    """
    if c.status == ComplaintStatus.deleted:
        raise Conflict("This entry is already deleted")
    if not (c.officer_id == user.id or (user.role == Role.sho and user.station_id == c.station_id)):
        raise Forbidden("Only the recording officer or the SHO can delete this entry")
    if confirm_reference_no.strip() != c.reference_no:
        raise Unprocessable("Reference number confirmation does not match")
    try:
        outcome = ComplaintOutcome(outcome).value
    except ValueError:
        raise Unprocessable("Choose whether the complaint was converted or not converted")
    previous = c.status.value
    n_seg = db.execute(delete(TranscriptSegment).where(TranscriptSegment.complaint_id == c.id)).rowcount
    n_ver = db.execute(delete(DraftVersion).where(DraftVersion.complaint_id == c.id)).rowcount
    n_tr = db.execute(delete(Translation).where(Translation.complaint_id == c.id)).rowcount
    c.complainant_enc = None
    c.final_text_enc = None
    c.wrapped_working_dek = None
    c.wrapped_final_dek = None
    c.status = ComplaintStatus.deleted
    c.outcome = outcome
    c.deleted_at, c.deleted_by = now(), user.id
    c.deletion_note = note.strip() or None
    return {"previous_status": previous, "outcome": outcome, "segments_deleted": n_seg, "versions_deleted": n_ver,
            "translations_deleted": n_tr, "keys_destroyed": True}
