from tests.conftest import auth, create_child, pair_child, parent_login


def _code(client, parent_token, child_id):
    r = client.post(f"/children/{child_id}/pairing-code", headers=auth(parent_token))
    assert r.status_code == 200
    return r.json()["code"]


def test_pairing_code_is_single_use(client):
    p = parent_login(client)
    child = create_child(client, p["token"])
    code = _code(client, p["token"], child["id"])

    r = client.post("/auth/pair", json={"code": code})
    assert r.status_code == 200
    assert r.json()["child"]["id"] == child["id"]

    assert client.post("/auth/pair", json={"code": code}).status_code == 400


def test_pairing_code_expires(client, clock):
    p = parent_login(client)
    child = create_child(client, p["token"])
    code = _code(client, p["token"], child["id"])
    clock.advance(minutes=11)
    assert client.post("/auth/pair", json={"code": code}).status_code == 400


def test_new_code_invalidates_previous(client):
    p = parent_login(client)
    child = create_child(client, p["token"])
    old = _code(client, p["token"], child["id"])
    new = _code(client, p["token"], child["id"])
    if old != new:
        assert client.post("/auth/pair", json={"code": old}).status_code == 400
    assert client.post("/auth/pair", json={"code": new}).status_code == 200


def test_pairing_rate_limited(client):
    statuses = [client.post("/auth/pair", json={"code": "000000"}).status_code for _ in range(6)]
    assert statuses[:5] == [400] * 5
    assert statuses[5] == 429


def test_pair_rejects_malformed_code(client):
    assert client.post("/auth/pair", json={"code": "12ab"}).status_code == 422


def test_child_token_cannot_use_parent_endpoints(client, family):
    cid = family["child_id"]
    assert client.get("/children", headers=family["child"]).status_code == 403
    assert client.post(f"/children/{cid}/pairing-code", headers=family["child"]).status_code == 403
    r = client.post(f"/children/{cid}/weeks", json={"start_date": "2026-12-28"}, headers=family["child"])
    assert r.status_code == 403


def test_parent_can_list_and_revoke_devices(client, family):
    cid = family["child_id"]
    devices = client.get(f"/children/{cid}/devices", headers=family["parent"]).json()
    assert [d["device_name"] for d in devices] == ["Kid iPhone"]

    r = client.delete(f"/children/{cid}/devices/{devices[0]['id']}", headers=family["parent"])
    assert r.status_code == 204
    assert client.get("/me", headers=family["child"]).status_code == 401
    assert client.get(f"/children/{cid}/devices", headers=family["parent"]).json() == []


def test_parent_cannot_revoke_own_session_as_device(client, family, app):
    cid = family["child_id"]
    me = client.get("/me", headers=family["parent"]).json()
    from sqlalchemy import select

    from app.models import AuthToken

    with app.state.session_factory() as db:
        parent_token_id = db.scalar(
            select(AuthToken.id).where(AuthToken.parent_id == me["parent_id"], AuthToken.role == "parent")
        )
    r = client.delete(f"/children/{cid}/devices/{parent_token_id}", headers=family["parent"])
    assert r.status_code == 404


def test_other_family_is_isolated(client, family):
    stranger = parent_login(client, sub="stranger")
    cid = family["child_id"]
    h = auth(stranger["token"])
    assert client.get(f"/children/{cid}/today", headers=h).status_code == 404
    assert client.post(f"/children/{cid}/pairing-code", headers=h).status_code == 404
    assert client.patch(f"/children/{cid}", json={"name": "x"}, headers=h).status_code == 404


def test_child_create_validates_timezone(client):
    p = parent_login(client)
    r = client.post("/children", json={"name": "a", "timezone": "Mars/Base"}, headers=auth(p["token"]))
    assert r.status_code == 422
    r = client.post("/children", json={"name": "a"}, headers=auth(p["token"]))
    assert r.json()["timezone"] == "Asia/Hong_Kong"
