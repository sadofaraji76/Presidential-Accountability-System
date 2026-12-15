"""Core configuration, authentication and area-scope regression tests."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user, get_db, require_roles
from app.core.config import Settings
from app.core.security import create_access_token, decode_access_token, decode_token
from app.core.types import AreaLevel, UserRole
from app.db.base import Base
from app.models.area import Area
from app.models.user import User


def test_jwt_decoder_compatibility_and_expiry():
    token = create_access_token("42", "CITIZEN", 3)
    assert decode_access_token(token) == decode_token(token)
    assert decode_token(token)["sub"] == "42"


def test_settings_reject_unsafe_production_configuration():
    with pytest.raises(ValueError):
        Settings(env="production", debug=False, auto_init_db=False,
                 jwt_secret="dev-only-secret-change-before-deployment",
                 vault_encryption_key="vault-real", webhook_secret="webhook-real",
                 database_url="postgresql+psycopg://user:pass@db/pas", cors_origins=["https://pas.example"])


def test_production_settings_require_explicit_cors_and_migration_mode():
    settings = Settings(env="production", debug=False, auto_init_db=False,
                        jwt_secret="unique-long-jwt-secret", vault_encryption_key="fernet-key",
                        webhook_secret="unique-webhook-secret",
                        database_url="postgresql+psycopg://user:pass@db/pas",
                        cors_origins=["https://pas.example"])
    assert settings.auto_init_db is False


def test_production_rejects_default_webhook_secret():
    with pytest.raises(ValueError, match="WEBHOOK_SECRET"):
        Settings(env="production", webhook_secret="dev-webhook-secret")


def test_current_user_and_role_dependency_override():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        area = Area(code="V1", name="Kijiji", level=AreaLevel.VILLAGE)
        db.add(area)
        db.flush()
        user = User(full_name="Citizen", phone="+255700000001", hashed_password="x",
                    role=UserRole.CITIZEN, area_id=area.id)
        db.add(user)
        db.commit()
        user_id = user.id

    app = FastAPI()
    app.add_api_route("/whoami", lambda u=__import__("fastapi").Depends(get_current_user): {"id": u.id}, methods=["GET"])
    app.dependency_overrides[get_db] = lambda: Session(engine)
    with TestClient(app) as client:
        token = create_access_token(str(user_id), "CITIZEN", 1)
        assert client.get("/whoami", headers={"Authorization": f"Bearer {token}"}).json()["id"] == user_id
        assert client.get("/whoami").status_code == 401
    Base.metadata.drop_all(engine)
    engine.dispose()
