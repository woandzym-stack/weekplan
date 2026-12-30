from datetime import timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.deps import Principal, get_clock, get_db, get_settings, load_child, require_parent
from app.models import AuthToken, Child, PairingCode, Role
from app.schemas import ChildCreate, ChildOut, ChildUpdate, DeviceOut, PairingCodeOut
from app.security import hash_pairing_code, new_pairing_code
from app.timeutil import Clock

router = APIRouter(tags=["children"])

MAX_CHILDREN = 10


@router.get("/children", response_model=List[ChildOut])
def list_children(principal: Principal = Depends(require_parent), db: Session = Depends(get_db)):
    return db.scalars(select(Child).where(Child.parent_id == principal.parent_id).order_by(Child.id)).all()


@router.post("/children", response_model=ChildOut, status_code=status.HTTP_201_CREATED)
def create_child(
    body: ChildCreate,
    principal: Principal = Depends(require_parent),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    count = len(db.scalars(select(Child.id).where(Child.parent_id == principal.parent_id)).all())
    if count >= MAX_CHILDREN:
        raise HTTPException(status.HTTP_409_CONFLICT, "too many children")
    child = Child(
        parent_id=principal.parent_id,
        name=body.name,
        timezone=body.timezone or settings.default_timezone,
    )
    db.add(child)
    db.commit()
    return child


@router.patch("/children/{child_id}", response_model=ChildOut)
def update_child(
    child_id: int,
    body: ChildUpdate,
    principal: Principal = Depends(require_parent),
    db: Session = Depends(get_db),
):
    child = load_child(db, principal, child_id)
    if body.name is not None:
        child.name = body.name
    if body.timezone is not None:
        child.timezone = body.timezone
    db.commit()
    return child


@router.post("/children/{child_id}/pairing-code", response_model=PairingCodeOut)
def create_pairing_code(
    child_id: int,
    principal: Principal = Depends(require_parent),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    clock: Clock = Depends(get_clock),
):
    child = load_child(db, principal, child_id)
    now = clock.now()

    # Only the newest code of a child is valid.
    db.execute(
        update(PairingCode)
        .where(PairingCode.child_id == child.id, PairingCode.used_at.is_(None), PairingCode.expires_at > now)
        .values(expires_at=now)
    )

    # Avoid two families holding the same active code at the same time.
    for _ in range(20):
        code = new_pairing_code()
        code_hash = hash_pairing_code(code, settings.secret_key)
        clash = db.scalar(
            select(PairingCode.id).where(
                PairingCode.code_hash == code_hash,
                PairingCode.used_at.is_(None),
                PairingCode.expires_at > now,
            )
        )
        if clash is None:
            break
    else:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "could not allocate a pairing code")

    expires_at = now + timedelta(minutes=settings.pairing_code_ttl_minutes)
    db.add(PairingCode(child_id=child.id, code_hash=code_hash, expires_at=expires_at))
    db.commit()
    return PairingCodeOut(code=code, expires_at=expires_at)


@router.get("/children/{child_id}/devices", response_model=List[DeviceOut])
def list_devices(child_id: int, principal: Principal = Depends(require_parent), db: Session = Depends(get_db)):
    child = load_child(db, principal, child_id)
    return db.scalars(
        select(AuthToken)
        .where(
            AuthToken.child_id == child.id,
            AuthToken.role == Role.CHILD.value,
            AuthToken.revoked_at.is_(None),
        )
        .order_by(AuthToken.id)
    ).all()


@router.delete("/children/{child_id}/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_device(
    child_id: int,
    device_id: int,
    principal: Principal = Depends(require_parent),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    child = load_child(db, principal, child_id)
    res = db.execute(
        update(AuthToken)
        .where(
            AuthToken.id == device_id,
            AuthToken.child_id == child.id,
            AuthToken.role == Role.CHILD.value,
            AuthToken.revoked_at.is_(None),
        )
        .values(revoked_at=clock.now())
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status.HTTP_404_NOT_FOUND, "device not found")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
