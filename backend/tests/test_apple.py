"""RealAppleClient against locally generated keys (no network)."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from app.apple import APPLE_ISSUER, AppleAuthError, RealAppleClient, hash_nonce
from app.config import Settings

BUNDLE = "com.example.weekplan"
RAW_NONCE = "raw-nonce-0123456789abcdef"


class _Key:
    def __init__(self, key):
        self.key = key


class _FakeJWKS:
    def __init__(self, public_key):
        self._public_key = public_key

    def get_signing_key_from_jwt(self, token):
        return _Key(self._public_key)


@pytest.fixture
def rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def client(rsa_key):
    c = RealAppleClient(Settings(_env_file=None, apple_bundle_id=BUNDLE))
    c._jwks = _FakeJWKS(rsa_key.public_key())
    return c


def _identity_token(key, **overrides):
    now = int(time.time())
    claims = {
        "iss": APPLE_ISSUER,
        "aud": BUNDLE,
        "sub": "001234.abcd",
        "iat": now,
        "exp": now + 600,
        "nonce": hash_nonce(RAW_NONCE),
        "email": "x@privaterelay.appleid.com",
    }
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"})


def test_valid_identity_token(client, rsa_key):
    ident = client.verify_identity_token(_identity_token(rsa_key), RAW_NONCE)
    assert ident.sub == "001234.abcd"
    assert ident.email == "x@privaterelay.appleid.com"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "com.other.app"},
        {"iss": "https://evil.example.com"},
        {"exp": int(time.time()) - 10},
        {"nonce": hash_nonce("another-nonce")},
    ],
)
def test_rejected_identity_tokens(client, rsa_key, overrides):
    with pytest.raises(AppleAuthError):
        client.verify_identity_token(_identity_token(rsa_key, **overrides), RAW_NONCE)


def test_rejects_token_signed_by_other_key(client):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(AppleAuthError):
        client.verify_identity_token(_identity_token(other), RAW_NONCE)


def test_client_secret_is_es256_and_cached(tmp_path):
    ec_key = ec.generate_private_key(ec.SECP256R1())
    pem = ec_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    key_path = tmp_path / "AuthKey_TEST.p8"
    key_path.write_bytes(pem)

    c = RealAppleClient(
        Settings(
            _env_file=None,
            apple_bundle_id=BUNDLE,
            apple_team_id="TEAM123456",
            apple_key_id="KEY1234567",
            apple_private_key_path=str(key_path),
        )
    )
    secret = c._get_client_secret()
    assert jwt.get_unverified_header(secret)["kid"] == "KEY1234567"
    claims = jwt.decode(secret, ec_key.public_key(), algorithms=["ES256"], audience=APPLE_ISSUER)
    assert claims["iss"] == "TEAM123456" and claims["sub"] == BUNDLE
    assert c._get_client_secret() == secret


def test_server_calls_skipped_when_not_configured(client):
    assert client.exchange_code("anything") is None
    client.revoke("anything")  # no exception, no network
