"""Create a demo station and one user per role. DEV / DEMO ONLY.

Usage: python -m scripts.seed
Passwords come from SEED_PASSWORD (default for local dev only).
"""
import os

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import Role, Station, User


def main() -> None:
    if os.getenv("APP_ENV") == "prod":
        raise SystemExit("Refusing to seed demo users in prod")
    if os.getenv("DEMO_MODE", "true").lower() in ("0", "false", "no"):
        print("DEMO_MODE is off: no demo users created")
        return
    pw = os.getenv("SEED_PASSWORD", "ChangeMe!2026dev")
    db = SessionLocal()
    try:
        st = db.execute(select(Station).where(Station.code == "DEMO-PS01")).scalar_one_or_none()
        if not st:
            st = Station(code="DEMO-PS01", name="Demo Police Station", district="Demo District", state="Demo State")
            db.add(st)
            db.flush()
        users = [("officer1", "Demo Officer", "SI", Role.officer), ("sho1", "Demo SHO", "Inspector", Role.sho),
                 ("admin1", "Demo Admin", None, Role.admin), ("auditor1", "Demo Auditor", None, Role.auditor)]
        for username, name, rank, role in users:
            if not db.execute(select(User).where(User.username == username)).scalar_one_or_none():
                db.add(User(username=username, full_name=name, rank=rank, role=role, badge_no=None,
                            station_id=st.id if role in (Role.officer, Role.sho) else None,
                            password_hash=hash_password(pw)))
        db.commit()
        print(f"Seeded station {st.code} and users officer1 / sho1 / admin1 / auditor1 (password from SEED_PASSWORD)")
    finally:
        db.close()


if __name__ == "__main__":
    main()
