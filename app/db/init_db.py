"""Create tables (idempotent) and, once, the first administrator.

Run before the web process starts:  python -m app.db.init_db
Set PAS_ADMIN_PHONE, PAS_ADMIN_PASSWORD (and optionally PAS_ADMIN_NAME) to create
the first ADMIN on an empty database. Passwords are never printed.
"""

from __future__ import annotations

import os

from sqlalchemy import select

import app.models  # noqa: F401 — register tables
from app.core.security import hash_password
from app.core.types import AreaLevel, UserRole
from app.db.base import Base
from app.db.session import SessionLocal, engine
from app.models.area import Area
from app.models.user import User


def main() -> None:
    Base.metadata.create_all(bind=engine)
    phone = os.environ.get("PAS_ADMIN_PHONE", "").strip()
    password = os.environ.get("PAS_ADMIN_PASSWORD", "")
    if not phone or not password:
        print("Tables ready. No admin bootstrap requested.")
        return
    if len(password) < 12:
        raise SystemExit("PAS_ADMIN_PASSWORD must be at least 12 characters.")
    with SessionLocal() as db:
        if db.scalars(select(User).limit(1)).first():
            print("Tables ready. Users already exist; admin bootstrap skipped.")
            return
        national = db.scalars(select(Area).where(Area.code == "TZ")).first()
        if national is None:
            national = Area(code="TZ", name="Tanzania", level=AreaLevel.NATIONAL)
            db.add(national)
            db.flush()
        db.add(User(full_name=os.environ.get("PAS_ADMIN_NAME", "Msimamizi wa Mfumo"), phone=phone,
                    role=UserRole.ADMIN, area_id=national.id, hashed_password=hash_password(password)))
        db.commit()
        print("Tables ready. First administrator created.")


if __name__ == "__main__":
    main()
