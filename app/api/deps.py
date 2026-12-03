"""Authentication, role guards and hierarchical area visibility dependencies."""

from collections.abc import Callable
from typing import TypeVar

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.core.types import AREA_LEVEL_NUMBER, AreaLevel, UserRole
from app.db.session import get_db
from app.models.area import Area
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)
T = TypeVar("T")


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    try:
        claims = decode_access_token(credentials.credentials)
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject.isdigit():
            raise ValueError("Invalid subject")
        user = db.get(User, int(subject))
    except (PyJWTError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from None
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account unavailable")
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    if credentials is None:
        return None
    return get_current_user(credentials, db)


def require_roles(*roles: UserRole) -> Callable[..., User]:
    allowed = set(roles)

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Role is not authorized")
        return user

    return dependency


def subtree_ids(db: Session, root_id: int) -> set[int]:
    """Return a hierarchy subtree without assuming database-specific features."""
    result = {root_id}
    frontier = [root_id]
    while frontier:
        children = set(db.scalars(select(Area.id).where(Area.parent_id.in_(frontier))).all())
        frontier = list(children - result)
        result.update(children)
    return result


def visible_area_ids(db: Session, user: User) -> set[int] | None:
    """None means unrestricted national/auditor access; empty set means none."""
    if user.role in {UserRole.ADMIN, UserRole.AUDITOR, UserRole.NATIONAL_OFFICER}:
        return None
    if user.area_id is None:
        return set()
    return subtree_ids(db, user.area_id)


def require_area_access(db: Session, user: User, area_id: int) -> Area:
    area = db.get(Area, area_id)
    if area is None:
        raise HTTPException(status_code=404, detail="Area not found")
    scope = visible_area_ids(db, user)
    if scope is not None and area_id not in scope:
        raise HTTPException(status_code=403, detail="Area is outside your authorized scope")
    return area


def can_manage_area(db: Session, user: User, area_id: int) -> bool:
    if user.role in {UserRole.ADMIN, UserRole.NATIONAL_OFFICER}:
        return True
    if user.area_id is None:
        return False
    user_area = db.get(Area, user.area_id)
    target = db.get(Area, area_id)
    if user_area is None or target is None:
        return False
    return (
        area_id in (visible_area_ids(db, user) or set())
        and AREA_LEVEL_NUMBER.get(user_area.level, 0) >= AREA_LEVEL_NUMBER.get(target.level, 0)
    )
