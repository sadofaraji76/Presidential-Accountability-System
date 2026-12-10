"""Encrypted citizen PII (vault). Complaints hold only the reference."""

from sqlalchemy import LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class CitizenVault(TimestampMixin, Base):
    __tablename__ = "citizen_vault"

    id: Mapped[int] = mapped_column(primary_key=True)
    vault_ref: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    encrypted_name: Mapped[bytes] = mapped_column(LargeBinary)
    encrypted_phone: Mapped[bytes] = mapped_column(LargeBinary)
