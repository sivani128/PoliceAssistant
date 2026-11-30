from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rbac import client_ip, current_user
from app.core.security import create_access_token, login_throttle, verify_password
from app.db.session import get_db
from app.models import User
from app.schemas import LoginIn, TokenOut, UserOut
from app.services import audit

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    if login_throttle.is_locked(body.username):
        audit.record(db, None, "auth.login_locked", "user", None, {"username": body.username}, ip)
        db.commit()
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many failed attempts. Try again later.")
    user = db.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        login_throttle.fail(body.username)
        audit.record(db, None, "auth.login_failed", "user", None, {"username": body.username}, ip)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid username or password")
    login_throttle.reset(body.username)
    audit.record(db, user, "auth.login", "user", user.id, {}, ip)
    return TokenOut(access_token=create_access_token(user.id, user.role.value),
                    expires_in=get_settings().jwt_ttl_minutes * 60, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.post("/refresh", response_model=TokenOut)
def refresh(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Sliding session: the UI refreshes while the officer is active; idle sessions expire."""
    return TokenOut(access_token=create_access_token(user.id, user.role.value),
                    expires_in=get_settings().jwt_ttl_minutes * 60, user=UserOut.model_validate(user))
