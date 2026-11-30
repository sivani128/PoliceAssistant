"""Password hashing (stdlib scrypt) and JWT handling."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import get_settings

_SCRYPT = dict(n=2**15, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, salt_b64, dk_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        dk = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt_b64), **_SCRYPT)
        return hmac.compare_digest(dk, base64.b64decode(dk_b64))
    except Exception:
        return False


def create_access_token(user_id: uuid.UUID, role: str) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "role": role, "iat": now, "exp": now + timedelta(minutes=s.jwt_ttl_minutes),
               "jti": uuid.uuid4().hex}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_token(token: str) -> dict:
    s = get_settings()
    return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])


class LoginThrottle:
    """In-process brute-force protection. Use Redis when running >1 replica."""

    def __init__(self):
        self._lock = threading.Lock()
        self._fails: dict[str, list[float]] = {}

    def is_locked(self, username: str) -> bool:
        s = get_settings()
        window = s.login_lockout_minutes * 60
        with self._lock:
            recent = [t for t in self._fails.get(username, []) if time.time() - t < window]
            self._fails[username] = recent
            return len(recent) >= s.login_max_failures

    def fail(self, username: str) -> None:
        with self._lock:
            self._fails.setdefault(username, []).append(time.time())

    def reset(self, username: str) -> None:
        with self._lock:
            self._fails.pop(username, None)


login_throttle = LoginThrottle()
