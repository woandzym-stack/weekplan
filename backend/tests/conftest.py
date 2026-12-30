from datetime import datetime, timedelta, timezone
from typing import List, Optional

import pytest
from fastapi.testclient import TestClient

from app.apple import AppleAuthError, AppleIdentity
from app.config import Settings
from app.main import create_app

# Wednesday 2026-12-30 12:00 in Hong Kong.
NOW = datetime(2026, 12, 30, 4, 0, tzinfo=timezone.utc)
NONCE = "n" * 32


class FakeApple:
    """identity_token 'valid:<sub>' is accepted; anything else is rejected."""

    def __init__(self):
        self.exchanged: List[str] = []
        self.revoked: List[str] = []
        self.fail_exchange = False

    def verify_identity_token(self, identity_token: str, raw_nonce: str) -> AppleIdentity:
        if not identity_token.startswith("valid:") or raw_nonce != NONCE:
            raise AppleAuthError("bad token")
        sub = identity_token.split(":", 1)[1]
        return AppleIdentity(sub=sub, email=f"{sub}@privaterelay.appleid.com")

    def exchange_code(self, authorization_code: str) -> Optional[str]:
        if self.fail_exchange:
            raise AppleAuthError("apple down")
        self.exchanged.append(authorization_code)
        return f"refresh-{authorization_code}"

    def revoke(self, refresh_token: str) -> None:
        self.revoked.append(refresh_token)


class FixedClock:
    def __init__(self, now: datetime):
        self.current = now

    def now(self) -> datetime:
        return self.current

    def advance(self, **kwargs) -> None:
        self.current += timedelta(**kwargs)


@pytest.fixture
def apple() -> FakeApple:
    return FakeApple()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def app(tmp_path, apple, clock):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        secret_key="test-secret-key-that-is-long-enough",
        pairing_max_attempts=5,
    )
    return create_app(settings, apple_client=apple, clock=clock)


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def parent_login(client, sub: str = "parent-1", code: Optional[str] = "code-1") -> dict:
    body = {"identity_token": f"valid:{sub}", "nonce": NONCE, "device_name": "Dad iPhone"}
    if code:
        body["authorization_code"] = code
    r = client.post("/auth/apple", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def create_child(client, parent_token: str, name: str = "小周") -> dict:
    r = client.post("/children", json={"name": name}, headers=auth(parent_token))
    assert r.status_code == 201, r.text
    return r.json()


def pair_child(client, parent_token: str, child_id: int) -> dict:
    r = client.post(f"/children/{child_id}/pairing-code", headers=auth(parent_token))
    assert r.status_code == 200, r.text
    r = client.post("/auth/pair", json={"code": r.json()["code"], "device_name": "Kid iPhone"})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def family(client):
    """Parent signed in, one child, child device paired."""
    p = parent_login(client)
    child = create_child(client, p["token"])
    c = pair_child(client, p["token"], child["id"])
    return {"parent": auth(p["token"]), "child": auth(c["token"]), "child_id": child["id"]}
