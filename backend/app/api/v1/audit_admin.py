import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import client_ip, require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models import AuditLog, Role, User
from app.schemas import AuditOut, UserCreate, UserOut
from app.services import audit

audit_router = APIRouter(prefix="/audit", tags=["audit"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])

auditor = require_roles(Role.auditor, Role.admin)
admin = require_roles(Role.admin)


@audit_router.get("", response_model=list[AuditOut])
def query(resource_id: str | None = None, action: str | None = None, actor_id: uuid.UUID | None = None,
          since: datetime | None = None, limit: int = 200, request: Request = None, user: User = Depends(auditor),
          db: Session = Depends(get_db)):
    q = select(AuditLog)
    if resource_id:
        q = q.where(AuditLog.resource_id == resource_id)
    if action:
        q = q.where(AuditLog.action == action)
    if actor_id:
        q = q.where(AuditLog.actor_id == actor_id)
    if since:
        q = q.where(AuditLog.ts >= since)
    rows = list(db.execute(q.order_by(AuditLog.id.desc()).limit(max(1, min(limit, 1000)))).scalars())
    audit.record(db, user, "audit.query", "audit", None, {"results": len(rows)}, client_ip(request))
    return rows


@audit_router.get("/verify")
def verify(request: Request, user: User = Depends(auditor), db: Session = Depends(get_db)):
    result = audit.verify_chain(db)
    audit.record(db, user, "audit.verify_chain", "audit", None, {"valid": result["valid"]}, client_ip(request))
    return result


@admin_router.get("/users", response_model=list[UserOut])
def list_users(user: User = Depends(admin), db: Session = Depends(get_db)):
    return list(db.execute(select(User).order_by(User.username)).scalars())


@admin_router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, request: Request, user: User = Depends(admin), db: Session = Depends(get_db)):
    if db.execute(select(User).where(User.username == body.username)).scalar_one_or_none():
        raise HTTPException(409, "Username taken")
    if body.role in (Role.officer, Role.sho) and not body.station_id:
        raise HTTPException(422, "Officers and SHOs must belong to a station")
    u = User(username=body.username, full_name=body.full_name, rank=body.rank, badge_no=body.badge_no,
             role=body.role, station_id=body.station_id, password_hash=hash_password(body.password))
    db.add(u)
    db.flush()
    audit.record(db, user, "admin.user_create", "user", u.id, {"role": body.role.value}, client_ip(request))
    return u


@admin_router.post("/users/{uid}/deactivate", response_model=UserOut)
def deactivate(uid: uuid.UUID, request: Request, user: User = Depends(admin), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404)
    u.is_active = False
    audit.record(db, user, "admin.user_deactivate", "user", u.id, {}, client_ip(request))
    return u
