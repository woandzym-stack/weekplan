import logging
from datetime import timedelta

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.apple import AppleAuthError, AppleClient
from app.config import Settings
from app.deps import (
    Principal,
    get_apple,
    get_clock,
    get_db,
    get_fernet,
    get_pair_limiter,
    get_principal,
    get_settings,
    require_parent,
)
from app.models import AuthToken, Child, PairingCode, Parent, Role
from app.schemas import (
    AppleSignInRequest,
    ChildAuthResponse,
    ChildOut,
    MeOut,
    PairRequest,
    ParentAuthResponse,
)
from app.security import SlidingWindowLimiter, hash_pairing_code, hash_token, new_token
from app.timeutil import Clock

log = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])


@router.post("/auth/apple", response_model=ParentAuthResponse)
def sign_in_with_apple(
    body: AppleSignInRequest,
    db: Session = Depends(get_db),
    apple: AppleClient = Depends(get_apple),
    fernet: Fernet = Depends(get_fernet),
    clock: Clock = Depends(get_clock),
):
    # Network calls first, before opening a write transaction on SQLite.
    try:
        identity = apple.verify_identity_token(body.identity_token, body.nonce)
    except AppleAuthError as exc:
        log.info("apple sign-in rejected: %s", exc)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid Apple identity token")

    refresh_token = None
    if body.authorization_code:
        try:
            refresh_token = apple.exchange_code(body.authorization_code)
        except Exception:  # login must not depend on Apple's token endpoint
            log.exception("apple authorization code exchange failed")

    parent = _get_or_create_parent(db, identity.sub, identity.email)
    if refresh_token:
        parent.apple_refresh_token_enc = fernet.encrypt(refresh_token.encode()).decode()

    token = new_token()
    db.add(
        AuthToken(
            token_hash=hash_token(token),
            role=Role.PARENT.value,
            parent_id=parent.id,
            device_name=body.device_name,
            last_seen_at=clock.now(),
        )
    )
    db.commit()
    return ParentAuthResponse(
        token=token,
        parent_id=parent.id,
        children=[ChildOut.model_validate(c) for c in parent.children],
    )


def _get_or_create_parent(db: Session, sub: str, email: str | None) -> Parent:
    parent = db.scalar(select(Parent).where(Parent.apple_sub == sub))
    if parent is None:
        try:
            parent = Parent(apple_sub=sub, email=email)
            db.add(parent)
            db.flush()
        except IntegrityError:
            # Concurrent first sign-in with the same Apple account.
            db.rollback()
            parent = db.scalar(select(Parent).where(Parent.apple_sub == sub))
            if parent is None:
                raise
    elif email and not parent.email:
        parent.email = email
    return parent


@router.post("/auth/pair", response_model=ChildAuthResponse)
def pair_device(
    body: PairRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    limiter: SlidingWindowLimiter = Depends(get_pair_limiter),
    clock: Clock = Depends(get_clock),
):
    client_key = request.client.host if request.client else "unknown"
    if not limiter.allow(client_key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many attempts, try again later")

    now = clock.now()
    code_hash = hash_pairing_code(body.code, settings.secret_key)
    candidate = db.scalar(
        select(PairingCode)
        .where(
            PairingCode.code_hash == code_hash,
            PairingCode.used_at.is_(None),
            PairingCode.expires_at > now,
        )
        .order_by(PairingCode.id.desc())
        .limit(1)
    )
    if candidate is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid or expired pairing code")

    # Claim atomically: only one device can consume a code.
    claimed = db.execute(
        update(PairingCode)
        .where(PairingCode.id == candidate.id, PairingCode.used_at.is_(None))
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid or expired pairing code")

    child = db.get(Child, candidate.child_id)
    token = new_token()
    db.add(
        AuthToken(
            token_hash=hash_token(token),
            role=Role.CHILD.value,
            parent_id=child.parent_id,
            child_id=child.id,
            device_name=body.device_name,
            last_seen_at=now,
        )
    )
    db.commit()
    return ChildAuthResponse(token=token, child=ChildOut.model_validate(child))


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
    clock: Clock = Depends(get_clock),
):
    db.execute(
        update(AuthToken)
        .where(AuthToken.id == principal.token_id, AuthToken.revoked_at.is_(None))
        .values(revoked_at=clock.now())
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeOut)
def me(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if principal.role is Role.CHILD:
        child = db.get(Child, principal.child_id)
        return MeOut(role="child", parent_id=principal.parent_id, child=ChildOut.model_validate(child))
    parent = db.get(Parent, principal.parent_id)
    return MeOut(
        role="parent",
        parent_id=parent.id,
        children=[ChildOut.model_validate(c) for c in parent.children],
    )


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    principal: Principal = Depends(require_parent),
    db: Session = Depends(get_db),
    apple: AppleClient = Depends(get_apple),
    fernet: Fernet = Depends(get_fernet),
):
    """App Store 5.1.1(v): in-app account deletion, revoking Sign in with Apple tokens."""
    parent = db.get(Parent, principal.parent_id)
    if parent.apple_refresh_token_enc:
        try:
            apple.revoke(fernet.decrypt(parent.apple_refresh_token_enc.encode()).decode())
        except Exception:
            # The deletion request must still be honoured (Apple TN3194).
            log.exception("apple token revocation failed for parent %s", parent.id)

    db.delete(parent)  # FK ON DELETE CASCADE removes children, weeks, tokens, codes
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
