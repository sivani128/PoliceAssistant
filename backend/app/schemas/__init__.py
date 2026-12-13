from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

import re
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import ComplaintStatus, DraftSource, Role
from app.services.lexicon import INCIDENT_CATEGORY_LABELS, RELATION_TYPES, SUPPORTED_NARRATION_LANGUAGES

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean(v: str) -> str:
    """Trim and drop invisible control characters (keeps every Indian script, newlines in addresses)."""
    return _CONTROL.sub("", v or "").strip()


def _ascii_digits(v: str) -> str:
    return "".join(str(unicodedata.digit(ch)) if unicodedata.digit(ch, None) is not None else ch for ch in v)


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class StationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: str
    district: str
    state: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    username: str
    full_name: str
    rank: str | None
    badge_no: str | None
    role: Role
    station: StationOut | None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    full_name: str
    password: str = Field(min_length=12)
    role: Role
    rank: str | None = None
    badge_no: str | None = None
    station_id: uuid.UUID | None = None


class ComplaintCreate(BaseModel):
    # empty or "auto": the statement language is detected from the conversation when the statement is prepared
    narration_language: str = Field(default="auto", min_length=2, max_length=8)
    incident_category: str | None = Field(default=None, max_length=64)

    @field_validator("narration_language")
    @classmethod
    def _lang(cls, v: str) -> str:
        if v != "auto" and v not in SUPPORTED_NARRATION_LANGUAGES:
            raise ValueError("Choose one of the supported statement languages")
        return v

    @field_validator("incident_category")
    @classmethod
    def _cat(cls, v: str | None) -> str | None:
        if v in (None, ""):
            return None
        if v not in INCIDENT_CATEGORY_LABELS:
            raise ValueError("Unknown type of matter")
        return v


class RegistrationIn(BaseModel):
    """Type of matter. The place and time of registration are not editable."""
    model_config = ConfigDict(extra="forbid")
    incident_category: str | None = Field(default=None, max_length=64)

    @field_validator("incident_category")
    @classmethod
    def _cat(cls, v: str | None) -> str | None:
        if v in (None, ""):
            return None
        if v not in INCIDENT_CATEGORY_LABELS:
            raise ValueError("Unknown type of matter")
        return v


class LanguageIn(BaseModel):
    narration_language: str = Field(min_length=2, max_length=8)

    @field_validator("narration_language")
    @classmethod
    def _lang(cls, v: str) -> str:
        if v not in SUPPORTED_NARRATION_LANGUAGES:
            raise ValueError("Choose one of the supported statement languages")
        return v


class ComplaintSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    reference_no: str
    status: ComplaintStatus
    narration_language: str
    incident_category: str | None
    language_auto: bool = False
    detected_language: str | None = None      # auto mode: shown at the top for the officer to confirm
    registered_place: str | None = None
    registered_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    finalized_at: datetime | None
    outcome: str | None = None
    deleted_at: datetime | None = None


class Complainant(BaseModel):
    name: str = Field(default="", max_length=200)
    relation: Literal["S/o", "D/o", "W/o", "C/o", ""] = ""
    relative_name: str = Field(default="", max_length=200)
    age: str = Field(default="", max_length=8)
    gender: str = Field(default="", max_length=32)
    address: str = Field(default="", max_length=600)
    phone: str = Field(default="", max_length=24)
    # who the complaint is for: the complainant themselves, or someone else (then: that person and their relation)
    filing_for: Literal["", "self", "other"] = ""
    victim_name: str = Field(default="", max_length=200)
    victim_relation: str = Field(default="", max_length=20)
    victim_age: str = Field(default="", max_length=8)
    # fields filled automatically from the conversation: {field: {value, quote, segment_id}}
    prefilled: dict[str, dict] = Field(default_factory=dict)

    @field_validator("name", "relative_name", "gender", "address", "victim_name")
    @classmethod
    def _text(cls, v: str) -> str:
        return _clean(v)

    @field_validator("age", "victim_age")
    @classmethod
    def _age(cls, v: str) -> str:
        v = _ascii_digits(_clean(v))
        if not v:
            return ""
        if not v.isdigit() or int(v) > 120:
            raise ValueError("Age must be a number from 0 to 120")
        return str(int(v))

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        v = _clean(v)
        if not v:
            return ""
        if not re.fullmatch(r"\+?[\d\s\-()]+", v):
            raise ValueError("Phone may contain only digits, spaces, dashes, brackets and a leading +")
        n = sum(ch.isdigit() for ch in v)
        if not 7 <= n <= 15:
            raise ValueError("Phone number must have 7 to 15 digits")
        return v

    @field_validator("victim_relation")
    @classmethod
    def _rel(cls, v: str) -> str:
        v = _clean(v)
        if v and v not in RELATION_TYPES:
            raise ValueError("Unknown relation")
        return v

    @field_validator("prefilled")
    @classmethod
    def _prefilled(cls, v: dict) -> dict:
        if len(v) > 20:
            raise ValueError("Too many prefilled fields")
        return v


class SegmentIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    speaker: Literal["complainant", "officer", "conversation"] = "conversation"
    language: str | None = Field(default=None, max_length=8)   # language it was typed in; converted if different


class SpeakerEdit(BaseModel):
    speaker: Literal["complainant", "officer"]


class SegmentEdit(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class Segment(BaseModel):
    id: str
    seq: int
    language: str
    source: str
    speaker: str = "complainant"
    spoken_language: str | None = None
    flags: list[dict] = []
    text: str
    original_text: str
    confidence: float | None
    duration_ms: int | None
    edited_by_officer: bool
    created_at: str
    detected_language: str | None = None      # auto mode: language identified so far, for the officer to confirm


class FlagModel(BaseModel):
    code: str
    severity: Literal["blocking", "warning", "info"] = "info"
    message: str = ""
    evidence: str | None = None
    acknowledged: bool = False


class Block(BaseModel):
    id: str | None = None
    text: str = Field(max_length=10000)
    source_segment_ids: list[str] = []
    origin: Literal["ai", "officer", "officer_edited"] = "officer"
    status: Literal["pending", "approved", "removed"] = "pending"
    flags: list[FlagModel] = []
    addition: bool = False            # proposed from "Add more details", not yet submitted


class MissingField(BaseModel):
    key: str = Field(max_length=40)
    label: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=600)
    source: str = Field(default="ai", max_length=20)
    status: Literal["open", "resolved", "not_applicable"] = "open"
    has_placeholder: bool = False
    question: str = Field(default="", max_length=400)            # a question the officer can ask
    importance: Literal["essential", "useful"] = "essential"


class ConsistencyAlert(BaseModel):
    id: str
    segment_a: str
    quote_a: str
    segment_b: str
    quote_b: str
    topic: str = "other"
    kind: str = "conflict"
    explanation: str = ""
    status: Literal["open", "clarified", "not_an_issue"] = "open"
    severity: Literal["major", "minor"] = "major"
    ask: str = ""                                               # a neutral question to clarify


class DraftContent(BaseModel):
    blocks: list[Block]
    missing_fields: list[MissingField]
    checklist: list[dict] = []
    consistency_alerts: list[ConsistencyAlert] = []
    needs_confirmation: list[dict] = []
    complainant_suggestions: list[dict] = []
    pending_addition_turns: list[str] = []
    omitted_segments: list[dict] = []
    draft_flags: list[FlagModel] = []
    prompt_version: str | None = None
    # incident date calculated by the app from the complainant's words ("कल" -> 12-12-2026); None if not said
    incident_date: dict | None = None
    people: list[dict] = []                 # people involved, with role and relation to the complainant
    other_speakers: list[dict] = []         # words said by someone other than the complainant
    unclear_parts: list[dict] = []          # overlapping / garbled speech
    category: str = ""


class DraftOut(BaseModel):
    version: int
    source: DraftSource
    created_at: datetime
    content: DraftContent
    readiness: list[str]
    model_info: dict | None = None


class AlertStatus(BaseModel):
    id: str
    status: Literal["open", "clarified", "not_an_issue"]


class OtherSpeakerStatus(BaseModel):
    id: str = Field(max_length=40)
    status: Literal["open", "confirmed", "ignored"]


class DraftSave(BaseModel):
    base_version: int = Field(ge=1)
    blocks: list[Block] = Field(max_length=200)
    missing_fields: list[MissingField] = Field(default=[], max_length=50)
    consistency_alerts: list[AlertStatus] = Field(default=[], max_length=100)
    other_speakers: list[OtherSpeakerStatus] = Field(default=[], max_length=100)





class ConsistencyOut(BaseModel):
    alerts: list[ConsistencyAlert]
    draft: DraftOut | None = None


class VersionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: int
    source: DraftSource
    author_id: uuid.UUID
    created_at: datetime
    model_info: dict | None


class ComplaintDetail(ComplaintSummary):
    complainant: Complainant
    segments: list[Segment]
    draft: DraftOut | None
    final_text: str | None
    final_text_sha256: str | None
    readback_confirmed_at: datetime | None
    purged_at: datetime | None
    stt_note: str | None = None


class ReadbackOut(BaseModel):
    text: str
    language: str


class FinalizeIn(BaseModel):
    readback_confirmed: bool
    attestation: bool


class TranslationOut(BaseModel):
    language: str
    text: str
    flags: list[FlagModel]
    edited_by_officer: bool
    verified: bool
    verified_at: str | None
    model_info: dict | None


class TranslationEdit(BaseModel):
    text: str = Field(min_length=1, max_length=50000)


class TranslationVerify(BaseModel):
    acknowledge_flags: bool = False


class PurgeIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)
    confirm_reference_no: str = Field(max_length=64)


class DeleteIn(BaseModel):
    outcome: Literal["converted", "not_converted"]
    note: str = Field(default="", max_length=300)
    confirm_reference_no: str = Field(max_length=64)


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ts: datetime
    actor_id: uuid.UUID | None
    actor_role: str | None
    action: str
    resource_type: str
    resource_id: str | None
    ip: str | None
    details: dict
    entry_hash: str
