"""Sign in with Apple: identity token verification, code exchange and revocation."""

import hashlib
import logging
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Protocol

import httpx
import jwt

from app.config import Settings

log = logging.getLogger(__name__)

APPLE_ISSUER = "https://appleid.apple.com"
APPLE_KEYS_URL = "https://appleid.apple.com/auth/keys"
APPLE_TOKEN_URL = "https://appleid.apple.com/auth/token"
APPLE_REVOKE_URL = "https://appleid.apple.com/auth/revoke"


class AppleAuthError(Exception):
    pass


@dataclass(frozen=True)
class AppleIdentity:
    sub: str
    email: Optional[str]


class AppleClient(Protocol):
    def verify_identity_token(self, identity_token: str, raw_nonce: str) -> AppleIdentity: ...

    def exchange_code(self, authorization_code: str) -> Optional[str]:
        """Return the refresh token, or None when server calls are not configured."""

    def revoke(self, refresh_token: str) -> None: ...


def hash_nonce(raw_nonce: str) -> str:
    # The iOS client sends SHA-256(raw nonce) to Apple and the raw nonce to us.
    return hashlib.sha256(raw_nonce.encode()).hexdigest()


class RealAppleClient:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._jwks = jwt.PyJWKClient(APPLE_KEYS_URL, cache_jwk_set=True, lifespan=3600, timeout=10)
        self._secret_lock = threading.Lock()
        self._client_secret: Optional[str] = None
        self._client_secret_exp = 0

    def verify_identity_token(self, identity_token: str, raw_nonce: str) -> AppleIdentity:
        try:
            signing_key = self._jwks.get_signing_key_from_jwt(identity_token)
            claims = jwt.decode(
                identity_token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._settings.apple_bundle_id,
                issuer=APPLE_ISSUER,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as exc:
            raise AppleAuthError(f"invalid identity token: {exc}") from exc

        if claims.get("nonce") != hash_nonce(raw_nonce):
            raise AppleAuthError("nonce mismatch")
        return AppleIdentity(sub=claims["sub"], email=claims.get("email"))

    def exchange_code(self, authorization_code: str) -> Optional[str]:
        if not self._settings.apple_server_calls_enabled:
            log.warning("Apple server calls not configured; skipping authorization code exchange")
            return None
        resp = httpx.post(
            APPLE_TOKEN_URL,
            data={
                "client_id": self._settings.apple_bundle_id,
                "client_secret": self._get_client_secret(),
                "code": authorization_code,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
        if resp.status_code != 200:
            raise AppleAuthError(f"code exchange failed: {resp.status_code} {resp.text[:200]}")
        return resp.json().get("refresh_token")

    def revoke(self, refresh_token: str) -> None:
        if not self._settings.apple_server_calls_enabled:
            log.warning("Apple server calls not configured; skipping token revocation")
            return
        resp = httpx.post(
            APPLE_REVOKE_URL,
            data={
                "client_id": self._settings.apple_bundle_id,
                "client_secret": self._get_client_secret(),
                "token": refresh_token,
                "token_type_hint": "refresh_token",
            },
            timeout=10,
        )
        if resp.status_code != 200:
            raise AppleAuthError(f"revoke failed: {resp.status_code} {resp.text[:200]}")

    def _get_client_secret(self) -> str:
        """ES256 JWT signed with the .p8 key, cached until close to expiry."""
        now = int(time.time())
        with self._secret_lock:
            if self._client_secret and self._client_secret_exp - now > 300:
                return self._client_secret
            s = self._settings
            private_key = Path(s.apple_private_key_path).read_text()
            exp = now + 24 * 3600  # Apple allows up to 6 months; keep it short.
            self._client_secret = jwt.encode(
                {"iss": s.apple_team_id, "iat": now, "exp": exp, "aud": APPLE_ISSUER, "sub": s.apple_bundle_id},
                private_key,
                algorithm="ES256",
                headers={"kid": s.apple_key_id},
            )
            self._client_secret_exp = exp
            return self._client_secret
