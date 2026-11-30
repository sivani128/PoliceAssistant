from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models import ComplaintStatus, DraftSource, Role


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
    narration_language: str = Field(min_length=2, max_length=8)
    incident_category: str | None = Field(default=None, max_length=64)


class LanguageIn(BaseModel):
    narration_language: str = Field(min_length=2, max_length=8)


class ComplaintSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    reference_no: str
    status: ComplaintStatus
    narration_language: str
    incident_category: str | None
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
    phone: str = Field(default="", max_length=20)
    # fields filled automatically from the conversation: {field: {value, quote, segment_id}}
    prefilled: dict[str, dict] = {}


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
    key: str
    label: str = ""
    note: str = ""
    source: str = "ai"
    status: Literal["open", "resolved", "not_applicable"] = "open"
    has_placeholder: bool = False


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


class DraftSave(BaseModel):
    base_version: int
    blocks: list[Block]
    missing_fields: list[MissingField] = []
    consistency_alerts: list[AlertStatus] = []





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
    confirm_reference_no: str


class DeleteIn(BaseModel):
    outcome: Literal["converted", "not_converted"]
    note: str = Field(default="", max_length=300)
    confirm_reference_no: str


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
