from tests.conftest import auth, parent_login

MON = "2026-12-28"
NEXT_MON = "2027-01-04"
ROUTINE = ["英文写作", "英文听力", "看书"]


def _plan_for_screenshot_week():
    """Roughly the family's spreadsheet for 12/28 - 1/3."""
    days = ["2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01"]
    subjects = {
        "2026-12-28": ["中国历史", "CES"],
        "2026-12-29": ["物理", "地理"],
        "2026-12-30": ["英文", "历史"],
        "2026-12-31": ["中文", "中国历史"],
        "2027-01-01": ["化学", "物理"],
        "2027-01-02": ["英文"],
        "2027-01-03": ["中文"],
    }
    tasks = [{"date": d, "title": t, "group": "routine"} for d in days for t in ROUTINE]
    tasks += [{"date": d, "title": s, "group": "subject"} for d, ss in subjects.items() for s in ss]
    goals = [
        {"title": "微信读书 150 分钟"},
        {"title": "英文写作 1800XP"},
        {"title": "aops 数论第 11 章"},
        {"title": "英语听力 4 篇"},
        {"title": "一套奥数题"},
        {"title": "HKOI 10 道题"},
        {"title": "挑战：连续 3 小时不用手机电脑"},
    ]
    return {"note": "考试周", "goals": goals, "tasks": tasks}


def _create_and_publish(client, family, start=MON, plan=None):
    cid = family["child_id"]
    r = client.post(f"/children/{cid}/weeks", json={"start_date": start}, headers=family["parent"])
    assert r.status_code == 201, r.text
    week = r.json()
    r = client.put(f"/weeks/{week['id']}/plan", json=plan or _plan_for_screenshot_week(), headers=family["parent"])
    assert r.status_code == 200, r.text
    r = client.post(f"/weeks/{week['id']}/publish", headers=family["parent"])
    assert r.status_code == 200, r.text
    return r.json()


def test_week_must_start_on_monday(client, family):
    r = client.post(
        f"/children/{family['child_id']}/weeks", json={"start_date": "2026-12-30"}, headers=family["parent"]
    )
    assert r.status_code == 422


def test_duplicate_week_conflicts(client, family):
    url = f"/children/{family['child_id']}/weeks"
    assert client.post(url, json={"start_date": MON}, headers=family["parent"]).status_code == 201
    assert client.post(url, json={"start_date": MON}, headers=family["parent"]).status_code == 409


def test_draft_hidden_from_child_until_published(client, family):
    cid = family["child_id"]
    r = client.post(f"/children/{cid}/weeks", json={"start_date": MON}, headers=family["parent"])
    week_id = r.json()["id"]
    client.put(f"/weeks/{week_id}/plan", json=_plan_for_screenshot_week(), headers=family["parent"])

    today = client.get(f"/children/{cid}/today", headers=family["child"]).json()
    assert today["week"] is None and today["tasks"] == []
    assert client.get(f"/children/{cid}/weeks/{MON}", headers=family["child"]).status_code == 404
    assert client.get(f"/children/{cid}/weeks", headers=family["child"]).json() == []

    client.post(f"/weeks/{week_id}/publish", headers=family["parent"])
    today = client.get(f"/children/{cid}/today", headers=family["child"]).json()
    assert today["date"] == "2026-12-30"
    assert [t["title"] for t in today["tasks"]] == ROUTINE + ["英文", "历史"]
    assert len(today["goals"]) == 7


def test_publish_twice_conflicts(client, family):
    week = _create_and_publish(client, family)
    assert client.post(f"/weeks/{week['id']}/publish", headers=family["parent"]).status_code == 409


def test_child_checks_today_and_past_but_not_future(client, family):
    week = _create_and_publish(client, family)
    by_date = {}
    for t in week["tasks"]:
        by_date.setdefault(t["date"], []).append(t)

    today_task = by_date["2026-12-30"][0]
    r = client.put(f"/tasks/{today_task['id']}/done", json={"done": True}, headers=family["child"])
    assert r.status_code == 200
    assert r.json()["done"] is True and r.json()["done_by"] == "child"

    past = by_date["2026-12-28"][0]
    assert client.put(f"/tasks/{past['id']}/done", json={"done": True}, headers=family["child"]).status_code == 200

    future = by_date["2026-12-31"][0]
    r = client.put(f"/tasks/{future['id']}/done", json={"done": True}, headers=family["child"])
    assert r.status_code == 409


def test_set_done_is_idempotent(client, family):
    week = _create_and_publish(client, family)
    task = next(t for t in week["tasks"] if t["date"] == "2026-12-30")
    url = f"/tasks/{task['id']}/done"
    first = client.put(url, json={"done": True}, headers=family["child"]).json()
    second = client.put(url, json={"done": True}, headers=family["child"]).json()
    assert second["done"] is True and second["done_at"] == first["done_at"]

    cleared = client.put(url, json={"done": False}, headers=family["child"]).json()
    assert cleared["done"] is False and cleared["done_at"] is None and cleared["done_by"] is None


def test_parent_preview_can_check_and_is_marked(client, family):
    week = _create_and_publish(client, family)
    cid = family["child_id"]
    preview = client.get(f"/children/{cid}/today", headers=family["parent"]).json()
    child_view = client.get(f"/children/{cid}/today", headers=family["child"]).json()
    assert preview == child_view

    task = preview["tasks"][0]
    r = client.put(f"/tasks/{task['id']}/done", json={"done": True}, headers=family["parent"])
    assert r.json()["done_by"] == "parent"


def test_stranger_cannot_check_task(client, family):
    week = _create_and_publish(client, family)
    stranger = parent_login(client, sub="stranger")
    task = week["tasks"][0]
    r = client.put(f"/tasks/{task['id']}/done", json={"done": True}, headers=auth(stranger["token"]))
    assert r.status_code == 404


def test_replace_plan_keeps_done_state_of_retained_tasks(client, family):
    week = _create_and_publish(client, family)
    tasks = week["tasks"]
    keep = next(t for t in tasks if t["date"] == "2026-12-30")
    client.put(f"/tasks/{keep['id']}/done", json={"done": True}, headers=family["child"])

    new_plan = {
        "note": "调整",
        "goals": [{"id": g["id"], "title": g["title"]} for g in week["goals"][:2]] + [{"title": "新目标"}],
        "tasks": [
            {"id": keep["id"], "date": keep["date"], "title": keep["title"], "group": keep["group"]},
            {"date": "2026-12-31", "title": "数学复习", "group": "subject"},
        ],
    }
    r = client.put(f"/weeks/{week['id']}/plan", json=new_plan, headers=family["parent"])
    assert r.status_code == 200, r.text
    detail = r.json()
    assert [g["title"] for g in detail["goals"]] == [week["goals"][0]["title"], week["goals"][1]["title"], "新目标"]
    assert len(detail["tasks"]) == 2
    kept = next(t for t in detail["tasks"] if t["id"] == keep["id"])
    assert kept["done"] is True and kept["done_by"] == "child"

    # Deleted task is gone for the child too.
    gone = next(t for t in tasks if t["id"] != keep["id"] and t["date"] == "2026-12-28")
    assert client.put(f"/tasks/{gone['id']}/done", json={"done": True}, headers=family["child"]).status_code == 404


def test_replace_plan_validation(client, family):
    week = _create_and_publish(client, family)
    url = f"/weeks/{week['id']}/plan"
    outside = {"tasks": [{"date": "2027-01-04", "title": "x"}]}
    assert client.put(url, json=outside, headers=family["parent"]).status_code == 422

    foreign = {"goals": [{"id": 999999, "title": "x"}]}
    assert client.put(url, json=foreign, headers=family["parent"]).status_code == 422

    gid = week["goals"][0]["id"]
    dup = {"goals": [{"id": gid, "title": "a"}, {"id": gid, "title": "b"}]}
    assert client.put(url, json=dup, headers=family["parent"]).status_code == 422

    blank = {"goals": [{"title": "   "}]}
    assert client.put(url, json=blank, headers=family["parent"]).status_code == 422


def test_weekend_review_flow_and_stats(client, family, clock):
    week = _create_and_publish(client, family)
    wid = week["id"]
    clock.advance(days=4)  # Sunday 2027-01-03

    for t in week["tasks"]:
        if t["title"] == "英文写作" or (t["title"] == "看书" and t["date"] != "2026-12-29"):
            client.put(f"/tasks/{t['id']}/done", json={"done": True}, headers=family["child"])

    goals = week["goals"]
    results = ["done", "partial", "done", "missed", "done", "partial"]
    for g, res in zip(goals, results):
        note = "1500 / 1800XP" if g["title"] == "英文写作 1800XP" else ""
        r = client.put(f"/goals/{g['id']}/result", json={"result": res, "note": note}, headers=family["parent"])
        assert r.status_code == 200
    # child cannot judge goals
    r = client.put(f"/goals/{goals[-1]['id']}/result", json={"result": "done"}, headers=family["child"])
    assert r.status_code == 403

    r = client.post(f"/weeks/{wid}/review", headers=family["parent"])
    assert r.status_code == 200
    stats = r.json()["stats"]
    assert stats["goals_done"] == 3 and stats["goals_partial"] == 2
    assert stats["goals_missed"] == 1 and stats["goals_pending"] == 1
    by_task = {(s["group"], s["title"]): (s["done"], s["total"]) for s in stats["by_task"]}
    assert by_task[("routine", "英文写作")] == (5, 5)
    assert by_task[("routine", "看书")] == (4, 5)
    assert by_task[("routine", "英文听力")] == (0, 5)

    # Reviewed week is locked.
    task = week["tasks"][0]
    assert client.put(f"/tasks/{task['id']}/done", json={"done": True}, headers=family["child"]).status_code == 409
    assert client.put(f"/weeks/{wid}/plan", json={}, headers=family["parent"]).status_code == 409
    assert client.put(f"/goals/{goals[0]['id']}/result", json={"result": "missed"}, headers=family["parent"]).status_code == 409

    # Reopen to fix a mistake.
    assert client.post(f"/weeks/{wid}/reopen", headers=family["parent"]).status_code == 200
    assert client.put(f"/goals/{goals[0]['id']}/result", json={"result": "missed"}, headers=family["parent"]).status_code == 200


def test_copy_from_previous_shifts_dates_and_resets_state(client, family, clock):
    week = _create_and_publish(client, family)
    task = next(t for t in week["tasks"] if t["date"] == "2026-12-30")
    client.put(f"/tasks/{task['id']}/done", json={"done": True}, headers=family["child"])
    client.put(f"/goals/{week['goals'][0]['id']}/result", json={"result": "done"}, headers=family["parent"])

    r = client.post(
        f"/children/{family['child_id']}/weeks",
        json={"start_date": NEXT_MON, "copy_from_previous": True},
        headers=family["parent"],
    )
    assert r.status_code == 201
    nxt = r.json()
    assert nxt["status"] == "draft"
    assert [g["title"] for g in nxt["goals"]] == [g["title"] for g in week["goals"]]
    assert all(g["result"] == "pending" for g in nxt["goals"])
    assert all(not t["done"] for t in nxt["tasks"])
    assert len(nxt["tasks"]) == len(week["tasks"])
    # Wednesday stays Wednesday.
    wed_titles = sorted(t["title"] for t in nxt["tasks"] if t["date"] == "2027-01-06")
    assert wed_titles == sorted(t["title"] for t in week["tasks"] if t["date"] == "2026-12-30")


def test_copy_without_previous_gives_empty_week(client, family):
    r = client.post(
        f"/children/{family['child_id']}/weeks",
        json={"start_date": MON, "copy_from_previous": True},
        headers=family["parent"],
    )
    assert r.json()["goals"] == [] and r.json()["tasks"] == []


def test_only_draft_can_be_deleted(client, family):
    week = _create_and_publish(client, family)
    assert client.delete(f"/weeks/{week['id']}", headers=family["parent"]).status_code == 409
    r = client.post(f"/children/{family['child_id']}/weeks", json={"start_date": NEXT_MON}, headers=family["parent"])
    assert client.delete(f"/weeks/{r.json()['id']}", headers=family["parent"]).status_code == 204


def test_today_uses_child_timezone(client, family, clock):
    _create_and_publish(client, family)
    cid = family["child_id"]
    # 2026-12-30 23:30 HKT == 15:30 UTC -> still Wednesday in HK.
    from datetime import datetime, timezone

    clock.current = datetime(2026, 12, 30, 15, 30, tzinfo=timezone.utc)
    assert client.get(f"/children/{cid}/today", headers=family["child"]).json()["date"] == "2026-12-30"
    # 16:30 UTC == 00:30 HKT Thursday.
    clock.current = datetime(2026, 12, 30, 16, 30, tzinfo=timezone.utc)
    assert client.get(f"/children/{cid}/today", headers=family["child"]).json()["date"] == "2026-12-31"
