"""All ORM models. Import from here so Alembic sees every table."""
import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (BigInteger, Boolean, DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint, Uuid)
from sqlalchemy.sql.expression import false as sa_false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Blob, JSONType


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Role(str, enum.Enum):
    officer = "officer"      # drafts complaints; sees own complaints
    sho = "sho"              # station house officer; sees station complaints, may purge
    admin = "admin"          # user management only; no complaint content
    auditor = "auditor"      # audit log only; no complaint content


class ComplaintStatus(str, enum.Enum):
    recording = "recording"
    review = "review"
    read_back = "read_back"
    finalized = "finalized"
    purged = "purged"
    deleted = "deleted"      # all content destroyed; only a tombstone (reference, outcome, who, when) remains


class ComplaintOutcome(str, enum.Enum):
    """Recorded by the officer when deleting an entry. The assistant never decides this."""
    converted = "converted"            # converted to an FIR
    not_converted = "not_converted"


class DraftSource(str, enum.Enum):
    ai_generated = "ai_generated"
    ai_regenerated = "ai_regenerated"
    officer_edit = "officer_edit"
    restore = "restore"
    ai_incorporated = "ai_incorporated"    # follow-up answers added
    ai_check = "ai_check"                  # consistency check results merged


class Station(Base):
    __tablename__ = "stations"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    district: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(100))


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    station_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stations.id"))
    username: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    rank: Mapped[str | None] = mapped_column(String(64))
    badge_no: Mapped[str | None] = mapped_column(String(64))
    role: Mapped[Role] = mapped_column(Enum(Role, name="user_role"))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    station: Mapped[Station | None] = relationship()


class ReferenceCounter(Base):
    """Per-station, per-year sequence for local complaint reference numbers."""
    __tablename__ = "reference_counters"
    station_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stations.id"), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, default=0)


class Complaint(Base):
    __tablename__ = "complaints"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    reference_no: Mapped[str] = mapped_column(String(64), unique=True)
    station_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stations.id"))
    officer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    status: Mapped[ComplaintStatus] = mapped_column(Enum(ComplaintStatus, name="complaint_status"),
                                                    default=ComplaintStatus.recording)
    narration_language: Mapped[str] = mapped_column(String(8))
    incident_category: Mapped[str | None] = mapped_column(String(64))
    # where and when the complaint was registered (defaults: the station, the time the complaint was started)
    registered_place: Mapped[str | None] = mapped_column(String(300))
    registered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # statement language not chosen yet: detected from the conversation when the statement is prepared
    language_auto: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    language_votes: Mapped[dict | None] = mapped_column(JSONType)       # characters heard per language (auto mode)

    @property
    def detected_language(self) -> str | None:
        """Auto mode: the language heard most so far (keys starting with "_" are counters, not languages)."""
        votes = {k: v for k, v in (self.language_votes or {}).items() if not k.startswith("_")}
        return max(votes, key=votes.get) if (self.language_auto and votes) else None

    wrapped_working_dek: Mapped[bytes | None] = mapped_column(Blob)   # NULL after purge = crypto-shredded
    wrapped_final_dek: Mapped[bytes | None] = mapped_column(Blob)     # NULL after full deletion
    complainant_enc: Mapped[bytes | None] = mapped_column(Blob)
    final_text_enc: Mapped[bytes | None] = mapped_column(Blob)
    final_text_sha256: Mapped[str | None] = mapped_column(String(64))

    readback_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    readback_confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    purged_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    purge_reason: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(String(16))           # converted | not_converted
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    deletion_note: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    station: Mapped[Station] = relationship()
    officer: Mapped[User] = relationship(foreign_keys=[officer_id])

    __table_args__ = (
        Index("ix_complaints_station_status", "station_id", "status", "created_at"),
        Index("ix_complaints_officer", "officer_id", "created_at"),
    )


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(Integer)
    language: Mapped[str] = mapped_column(String(8))
    text_enc: Mapped[bytes] = mapped_column(Blob)
    original_text_enc: Mapped[bytes] = mapped_column(Blob)
    source: Mapped[str] = mapped_column(String(16), default="speech")   # speech | typed
    speaker: Mapped[str] = mapped_column(String(16), default="complainant", server_default="complainant")
    spoken_language: Mapped[str | None] = mapped_column(String(8))      # language actually spoken in this turn
    flags: Mapped[list] = mapped_column(JSONType, default=list)        # language-conversion checks
    confidence: Mapped[float | None] = mapped_column(Float)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    edited_by_officer: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("complaint_id", "seq"),)


class DraftVersion(Base):
    __tablename__ = "draft_versions"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    source: Mapped[DraftSource] = mapped_column(Enum(DraftSource, name="draft_source"))
    content_enc: Mapped[bytes] = mapped_column(Blob)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    model_info: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (UniqueConstraint("complaint_id", "version"),)


class Translation(Base):
    __tablename__ = "translations"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    complaint_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("complaints.id", ondelete="CASCADE"))
    language: Mapped[str] = mapped_column(String(8))
    text_enc: Mapped[bytes] = mapped_column(Blob)
    flags: Mapped[list] = mapped_column(JSONType, default=list)
    edited_by_officer: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    model_info: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    __table_args__ = (UniqueConstraint("complaint_id", "language"),)


class AuditLog(Base):
    """Append-only (enforced by DB trigger in migration 0001) and hash-chained."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    actor_role: Mapped[str | None] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(64))
    resource_type: Mapped[str] = mapped_column(String(32))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    ip: Mapped[str | None] = mapped_column(String(45))
    details: Mapped[dict] = mapped_column(JSONType, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64), unique=True)

    __table_args__ = (Index("ix_audit_resource", "resource_type", "resource_id"), Index("ix_audit_ts", "ts"))


class OfficerVoiceprint(Base):
    """Officer's encrypted voice embedding for automatic speaker detection. Biometric data:
    created only with the officer's consent; the officer can delete it at any time. No audio is kept."""
    __tablename__ = "officer_voiceprints"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    wrapped_dek: Mapped[bytes] = mapped_column(Blob)
    embedding_enc: Mapped[bytes] = mapped_column(Blob)
    model_name: Mapped[str] = mapped_column(String(64))
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SuggestionEvent(Base):
    """POST-MVP: question-recommendation telemetry. Contains no narrative or PII."""
    __tablename__ = "suggestion_events"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    category: Mapped[str] = mapped_column(String(64))
    question_key: Mapped[str] = mapped_column(String(64))
    pack_version: Mapped[str] = mapped_column(String(32))
    shown_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    officer_marked_asked: Mapped[bool] = mapped_column(Boolean, default=False)
    answer_added: Mapped[bool] = mapped_column(Boolean, default=False)
    officer_id_hash: Mapped[str] = mapped_column(String(64))
