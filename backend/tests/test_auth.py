from sqlalchemy import func, select

from app.models import AuthToken, Child, Parent, Week
from tests.conftest import NONCE, auth, create_child, pair_child, parent_login


def test_sign_in_creates_parent_and_stores_encrypted_refresh_token(client, app, apple):
    data = parent_login(client, sub="abc", code="code-xyz")
    assert data["role"] == "parent"
    assert data["children"] == []
    assert apple.exchanged == ["code-xyz"]

    with app.state.session_factory() as db:
        parent = db.scalar(select(Parent).where(Parent.apple_sub == "abc"))
        assert parent.email == "abc@privaterelay.appleid.com"
        assert parent.apple_refresh_token_enc
        assert "refresh-code-xyz" not in parent.apple_refresh_token_enc
        assert app.state.fernet.decrypt(parent.apple_refresh_token_enc.encode()) == b"refresh-code-xyz"


def test_second_sign_in_reuses_parent(client, app):
    first = parent_login(client, sub="same")
    second = parent_login(client, sub="same", code=None)
    assert first["parent_id"] == second["parent_id"]
    assert first["token"] != second["token"]
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Parent)) == 1


def test_sign_in_survives_apple_exchange_failure(client, apple):
    apple.fail_exchange = True
    data = parent_login(client)
    assert data["token"]


def test_invalid_identity_token_rejected(client):
    r = client.post("/auth/apple", json={"identity_token": "forged", "nonce": NONCE})
    assert r.status_code == 401


def test_missing_or_bad_bearer(client):
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers=auth("wp_nope")).status_code == 401


def test_me_for_parent_and_child(client, family):
    r = client.get("/me", headers=family["parent"])
    assert r.json()["role"] == "parent"
    assert [c["id"] for c in r.json()["children"]] == [family["child_id"]]

    r = client.get("/me", headers=family["child"])
    assert r.json()["role"] == "child"
    assert r.json()["child"]["id"] == family["child_id"]


def test_logout_revokes_token(client):
    token = parent_login(client)["token"]
    assert client.post("/auth/logout", headers=auth(token)).status_code == 204
    assert client.get("/me", headers=auth(token)).status_code == 401


def test_child_cannot_delete_account(client, family):
    assert client.delete("/me", headers=family["child"]).status_code == 403


def test_delete_account_revokes_apple_and_removes_everything(client, app, apple, family):
    client.post(
        f"/children/{family['child_id']}/weeks",
        json={"start_date": "2026-12-28"},
        headers=family["parent"],
    )
    other = parent_login(client, sub="other-family")
    create_child(client, other["token"], name="别人家")

    assert client.delete("/me", headers=family["parent"]).status_code == 204
    assert apple.revoked == ["refresh-code-1"]

    assert client.get("/me", headers=family["parent"]).status_code == 401
    assert client.get("/me", headers=family["child"]).status_code == 401
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Parent)) == 1
        assert db.scalar(select(func.count()).select_from(Child)) == 1
        assert db.scalar(select(func.count()).select_from(Week)) == 0
        remaining_parent_ids = set(db.scalars(select(AuthToken.parent_id)).all())
        assert remaining_parent_ids == {other["parent_id"]}
