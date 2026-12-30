from dataclasses import dataclass
from datetime import timedelta
from typing import Iterator, Optional

from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.apple import AppleClient
from app.config import Settings
from app.models import AuthToken, Child, Role, Week
from app.security import SlidingWindowLimiter, hash_token
from app.timeutil import Clock

_bearer = HTTPBearer(auto_error=False)
LAST_SEEN_RESOLUTION = timedelta(minutes=5)


@dataclass(frozen=True)
class Principal:
    token_id: int
    role: Role
    parent_id: int
    child_id: Optional[int]


def get_db(request: Request) -> Iterator[Session]:
    db: Session = request.app.state.session_factory()
    try:
        yield db
    finally:
        db.close()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_apple(request: Request) -> AppleClient:
    return request.app.state.apple_client


def get_fernet(request: Request) -> Fernet:
    return request.app.state.fernet


def get_clock(request: Request) -> Clock:
    return request.app.state.clock


def get_pair_limiter(request: Request) -> SlidingWindowLimiter:
    return request.app.state.pair_limiter


def get_principal(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    row = db.scalar(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(creds.credentials),
            AuthToken.revoked_at.is_(None),
        )
    )
    if row is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token")

    now = clock.now()
    # Throttle writes: SQLite serialises writers, don't write on every request.
    if row.last_seen_at is None or now - row.last_seen_at > LAST_SEEN_RESOLUTION:
        row.last_seen_at = now
        db.commit()
    return Principal(token_id=row.id, role=Role(row.role), parent_id=row.parent_id, child_id=row.child_id)


def require_parent(principal: Principal = Depends(get_principal)) -> Principal:
    if principal.role is not Role.PARENT:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "parent only")
    return principal


def load_child(db: Session, principal: Principal, child_id: int) -> Child:
    """Child visible to the caller: the parent's own child, or the paired child itself.
    Returns 404 rather than 403 so ids of other families are not revealed."""
    child = db.get(Child, child_id)
    if child is not None:
        if principal.role is Role.PARENT and child.parent_id == principal.parent_id:
            return child
        if principal.role is Role.CHILD and principal.child_id == child.id:
            return child
    raise HTTPException(status.HTTP_404_NOT_FOUND, "child not found")


def load_week_for_parent(db: Session, principal: Principal, week_id: int) -> Week:
    week = db.get(Week, week_id)
    if week is not None:
        child = db.get(Child, week.child_id)
        if child is not None and child.parent_id == principal.parent_id:
            return week
    raise HTTPException(status.HTTP_404_NOT_FOUND, "week not found")
