"""Auth schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.core.types import UserRole


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=9, max_length=32, pattern=r"^\+?[0-9]{9,15}$")
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.CITIZEN
    area_id: int | None = None  # required for VEO/WEO/… accounts


class LoginIn(BaseModel):
    phone: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    full_name: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    phone: str
    role: UserRole
    area_id: int | None
    integrity_points: int
    is_active: bool
