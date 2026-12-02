"""Test configuration: isolated file-free SQLite database per test."""

from __future__ import annotations

import os
from collections.abc import Generator
from datetime import UTC, datetime

# Configure the app BEFORE importing it: tests use an isolated in-memory DB
# and disable startup table creation (tests manage their own schema).
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["AUTO_INIT_DB"] = "false"
os.environ["WEBHOOK_SECRET"] = "test-webhook-secret"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.core.types import AreaLevel, UserRole
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.area import Area
from app.models.user import User

TEST_PASSWORD = "Test1234!"

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(
    bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
)


@pytest.fixture(autouse=True)
def db() -> Generator[Session, None, None]:
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def client(db: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def core(db: Session) -> dict:
    """Minimal five-level hierarchy + one user per role."""
    areas: dict[str, Area] = {}

    def add(code: str, name: str, level: AreaLevel, parent: Area | None) -> Area:
        area = Area(code=code, name=name, level=level,
                    parent_id=parent.id if parent else None)
        db.add(area)
        db.flush()
        areas[code] = area
        return area

    tz = add("TZ", "Tanzania", AreaLevel.NATIONAL, None)
    region = add("REG-1", "Mkoa wa Dodoma", AreaLevel.REGION, tz)
    council = add("CC-1", "Halmashauri ya Dodoma", AreaLevel.COUNCIL, region)
    ward = add("WRD-1", "Kikuyu Kaskazini", AreaLevel.WARD, council)
    village = add("VIL-1", "Mtumba", AreaLevel.VILLAGE, ward)

    def user(name: str, phone: str, role: UserRole, area: Area | None) -> User:
        u = User(full_name=name, phone=phone, role=role,
                 area_id=area.id if area else None,
                 hashed_password=hash_password(TEST_PASSWORD))
        db.add(u)
        db.flush()
        return u

    users = {
        "admin": user("Admin Mfumo", "+255700000001", UserRole.ADMIN, None),
        "national": user("Nelly Nchini", "+255700000002", UserRole.NATIONAL_OFFICER, tz),
        "region": user("Robert Mkoa", "+255700000003", UserRole.REGION_OFFICER, region),
        "council": user("Diana Ded", "+255700000004", UserRole.COUNCIL_OFFICER, council),
        "weo": user("William Weo", "+255700000005", UserRole.WEO, ward),
        "veo": user("Victor Veo", "+255700000006", UserRole.VEO, village),
        "police": user("Pendo Polisi", "+255700000007", UserRole.POLICE, ward),
        "auditor": user("Amina Auditor", "+255700000008", UserRole.AUDITOR, None),
        "citizen": user("Juma Mwananchi", "+255710000001", UserRole.CITIZEN, village),
    }
    db.commit()
    return {
        "areas": areas,
        "users": users,
        "village_id": village.id,
        "ward_id": ward.id,
        "council_id": council.id,
        "region_id": region.id,
        "national_id": tz.id,
    }


def login(client: TestClient, phone: str) -> str:
    response = client.post(
        "/api/v1/auth/login",
        json={"phone": phone, "password": TEST_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth_header(client: TestClient, phone: str) -> dict:
    return {"Authorization": f"Bearer {login(client, phone)}"}


def utcnow() -> datetime:
    return datetime.now(UTC)
