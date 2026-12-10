"""Area helpers: hierarchy traversal and role-based visibility."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.types import AREA_LEVEL_NUMBER, AreaLevel, UserRole
from app.models.area import Area
from app.models.user import User


def subtree_ids(db: Session, area_id: int) -> set[int]:
    """All IDs in the area subtree (BFS). A user sees their subtree only."""
    ids = {area_id}
    frontier = [area_id]
    while frontier:
        children = db.scalars(
            select(Area.id).where(Area.parent_id.in_(frontier))
        ).all()
        frontier = [cid for cid in children if cid not in ids]
        ids.update(frontier)
    return ids


def visible_area_ids(db: Session, user: User) -> set[int] | None:
    """None → sees everything (national command centre / auditors)."""
    if user.role in (UserRole.NATIONAL_OFFICER, UserRole.AUDITOR, UserRole.ADMIN):
        return None
    if user.area_id is None:
        return set()
    return subtree_ids(db, user.area_id)


def min_level_of(user: User) -> int:
    """Numeric level of the user's area (1=village … 5=national)."""
    if user.role in (UserRole.NATIONAL_OFFICER, UserRole.AUDITOR, UserRole.ADMIN):
        return AREA_LEVEL_NUMBER[AreaLevel.NATIONAL]
    if user.area_id is None:
        return 0
    area = db_area_level(user)
    return AREA_LEVEL_NUMBER.get(area, 0) if area else 0


def db_area_level(user: User) -> AreaLevel | None:
    """Level of the user's own area (lazy — requires the area to be loaded)."""
    return user.area.level if user.area is not None else None


def ensure_level_at_least(user: User, minimum: int) -> bool:
    return min_level_of(user) >= minimum
