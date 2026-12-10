"""Encrypted citizen identity vault; PII stays outside operational case tables."""
from __future__ import annotations
import base64, hashlib, uuid
from datetime import UTC, datetime
from cryptography.fernet import Fernet
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.vault import CitizenVault

def _secret(value) -> str:
    return value.get_secret_value() if hasattr(value, "get_secret_value") else str(value or "")

def _fernet() -> Fernet:
    key = _secret(settings.vault_encryption_key)
    if not key:
        derived = hashlib.sha256(_secret(settings.jwt_secret).encode("utf-8")).digest()
        key = base64.urlsafe_b64encode(derived).decode("utf-8")
    return Fernet(key.encode("utf-8"))

def create_citizen_ref(db: Session, name: str | None, phone: str | None) -> str:
    f = _fernet()
    ref = f"PAS-V-{uuid.uuid4().hex[:12].upper()}"
    db.add(CitizenVault(vault_ref=ref, encrypted_name=f.encrypt((name or "").encode()), encrypted_phone=f.encrypt((phone or "").encode())))
    return ref

def unlock_citizen(db: Session, vault_ref: str) -> dict[str, str | datetime] | None:
    entry = db.query(CitizenVault).filter(CitizenVault.vault_ref == vault_ref).first()
    if entry is None:
        return None
    f = _fernet()
    return {"vault_ref": entry.vault_ref, "name": f.decrypt(bytes(entry.encrypted_name)).decode(), "phone": f.decrypt(bytes(entry.encrypted_phone)).decode(), "created_at": entry.created_at or datetime.now(UTC)}
