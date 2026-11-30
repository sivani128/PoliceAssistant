"""Hash-chained audit log.

Rule: `details` must never contain narration, transcript, draft or complainant
content — only identifiers, counts, statuses and model metadata.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import AuditLog, User

GENESIS = "0" * 64
_FORBIDDEN_KEYS = {"text", "transcript", "draft", "content", "narration", "complainant", "name", "address", "phone"}


def _canonical(entry: dict) -> str:
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def compute_hash(prev_hash: str, fields: dict) -> str:
    return hashlib.sha256((prev_hash + _canonical(fields)).encode()).hexdigest()


def _hash_fields(e: AuditLog) -> dict:
    return {"ts": e.ts.astimezone(timezone.utc).isoformat() if e.ts.tzinfo else e.ts.isoformat() + "+00:00",
            "actor_id": str(e.actor_id) if e.actor_id else None,
            "actor_role": e.actor_role, "action": e.action, "resource_type": e.resource_type,
            "resource_id": e.resource_id, "ip": e.ip, "details": e.details}


def record(db: Session, actor: User | None, action: str, resource_type: str, resource_id: str | uuid.UUID | None,
           details: dict | None = None, ip: str | None = None) -> AuditLog:
    details = details or {}
    bad = _FORBIDDEN_KEYS & set(details)
    if bad:
        raise ValueError(f"Audit details must not contain content fields: {bad}")

    if db.bind and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(7461001)"))  # serialise chain appends
    last = db.execute(select(AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1)).scalar()
    prev = last or GENESIS

    entry = AuditLog(ts=datetime.now(timezone.utc), actor_id=actor.id if actor else None,
                     actor_role=actor.role.value if actor else None, action=action, resource_type=resource_type,
                     resource_id=str(resource_id) if resource_id else None, ip=ip, details=details, prev_hash=prev)
    entry.entry_hash = compute_hash(prev, _hash_fields(entry))
    db.add(entry)
    db.flush()
    return entry


def verify_chain(db: Session, batch: int = 5000) -> dict:
    prev = GENESIS
    checked = 0
    last_id = 0
    while True:
        rows = db.execute(select(AuditLog).where(AuditLog.id > last_id).order_by(AuditLog.id).limit(batch)).scalars().all()
        if not rows:
            break
        for e in rows:
            if e.prev_hash != prev or compute_hash(prev, _hash_fields(e)) != e.entry_hash:
                return {"valid": False, "checked": checked, "broken_at_id": e.id}
            prev = e.entry_hash
            checked += 1
            last_id = e.id
    return {"valid": True, "checked": checked, "head": prev}
