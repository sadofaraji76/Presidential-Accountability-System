"""Local small contract & tender notices (Section 6C.7)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.types import TransparencyLevel, UserRole
from app.db.session import get_db
from app.models.contract import LocalContract
from app.models.user import User
from app.schemas.contract import ContractCreate, ContractOut
from app.services.areas import visible_area_ids

router = APIRouter(prefix="/contracts", tags=["contracts"])

MANAGEMENT = (UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER,
              UserRole.NATIONAL_OFFICER, UserRole.ADMIN)


@router.post("", response_model=ContractOut, status_code=201)
def create_contract(
    payload: ContractCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LocalContract:
    """Short notice after award: contractor, amount, scope, duration —
    visible to residents under the Graduated Transparency Ladder."""
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ngazi ya halmashati inahitajika.")
    contract = LocalContract(**payload.model_dump())
    db.add(contract)
    db.commit()
    db.refresh(contract)
    return contract


@router.get("", response_model=list[ContractOut])
def list_contracts(
    area_id: int | None = None,
    limit: int = Query(default=50, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> list[LocalContract]:
    q = select(LocalContract)
    scope = visible_area_ids(db, current)
    if scope is not None:
        q = q.where(LocalContract.area_id.in_(scope))
    if area_id is not None:
        q = q.where(LocalContract.area_id == area_id)
    return list(db.scalars(q.order_by(LocalContract.id.desc()).limit(limit)))


@router.get("/{contract_id}", response_model=ContractOut)
def get_contract(
    contract_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LocalContract:
    contract = db.get(LocalContract, contract_id)
    if contract is None:
        raise HTTPException(404, "Kandarasi haipo.")
    if contract.transparency_level == TransparencyLevel.L1_INTERNAL and current.role not in (
        UserRole.COUNCIL_OFFICER, UserRole.REGION_OFFICER, UserRole.NATIONAL_OFFICER,
        UserRole.AUDITOR, UserRole.ADMIN,
    ):
        raise HTTPException(
            403,
            "Notisi hii bado iko L1 (ya ndani) kwa ngazi ya Transparency Ladder.",
        )
    return contract


@router.post("/{contract_id}/complete", response_model=ContractOut)
def complete_contract(
    contract_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
) -> LocalContract:
    if current.role not in MANAGEMENT:
        raise HTTPException(403, "Ngazi ya halmashati inahitajika.")
    contract = db.get(LocalContract, contract_id)
    if contract is None:
        raise HTTPException(404, "Kandarasi haipo.")
    contract.is_completed = True
    db.commit()
    db.refresh(contract)
    return contract
