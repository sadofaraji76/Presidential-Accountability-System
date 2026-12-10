"""Authentication endpoints for citizen accounts."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.hashchain import record_audit
from app.core.security import create_access_token, hash_password, verify_password
from app.core.types import UserRole
from app.db.session import get_db
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(min_length=9, max_length=32, pattern=r"^\+?[0-9]{9,15}$")
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.CITIZEN
    area_id: int | None = None


class LoginIn(BaseModel):
    phone: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    phone: str
    role: UserRole
    area_id: int | None
    integrity_points: int
    is_active: bool


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: UserRole
    full_name: str


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, db: Session = Depends(get_db)) -> User:
    if payload.role != UserRole.CITIZEN:
        raise HTTPException(422, "Akaunti za watumishi hutolewa na msimamizi; raia hawawezi kujipa jukumu.")
    if db.scalar(select(User.id).where(User.phone == payload.phone)) is not None:
        raise HTTPException(409, "Phone number is already registered")
    user = User(full_name=payload.full_name, phone=payload.phone,
                hashed_password=hash_password(payload.password), role=UserRole.CITIZEN,
                area_id=payload.area_id)
    db.add(user)
    try:
        db.flush()
        record_audit(db, actor=f"public:{payload.phone}", action="USER_REGISTERED",
                     entity="user", entity_id=user.id, payload={"role": UserRole.CITIZEN.value})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Phone number is already registered") from None
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)) -> TokenOut:
    user = db.scalar(select(User).where(User.phone == payload.phone))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(401, "Phone number or password is incorrect")
    if not user.is_active:
        raise HTTPException(403, "Account is disabled")
    role = getattr(user.role, "value", user.role)
    token = create_access_token(str(user.id), str(role), user.area_id)
    return TokenOut(access_token=token, role=role, full_name=user.full_name)


@router.get("/me", response_model=UserOut)
def me(current: User = Depends(get_current_user)) -> User:
    return current
