from datetime import datetime, timedelta, timezone


def test_login_and_me(client, world, as_):
    r = client.post("/api/auth/login", json={"email": "owner@t.io", "password": "wrong-password"})
    assert r.status_code == 401
    me = client.get("/api/auth/me", headers=as_("owner")).json()
    assert me["role"] == "owner" and len(me["branches"]) == 2
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_password_hash_never_returned(client, world, as_):
    body = client.get("/api/employees?page_size=100", headers=as_("owner")).text
    assert "password" not in body


def test_tenant_isolation(client, world, as_):
    # Owner of another organisation cannot see or touch this org's data
    assert client.get(f"/api/branches/{world['b1']}", headers=as_("outsider")).status_code == 404
    names = [b["name"] for b in client.get("/api/branches", headers=as_("outsider")).json()]
    assert names == ["Elsewhere"]
    r = client.post("/api/projects", headers=as_("outsider"), json={"title": "Steal", "category": "wedding", "branch_id": world["b1"]})
    assert r.status_code == 403


def test_branch_manager_scoped_to_branch(client, world, as_):
    r = client.post("/api/projects", headers=as_("manager2"), json={"title": "Wrong branch", "category": "wedding", "branch_id": world["b1"]})
    assert r.status_code == 403
    r = client.get("/api/branches", headers=as_("manager2")).json()
    assert [b["name"] for b in r] == ["Pune"]
    # X-Branch-Id cannot be used to escalate
    r = client.get("/api/tasks", headers={**as_("manager2"), "X-Branch-Id": world["b1"]})
    assert r.status_code == 403


def test_role_guards(client, world, as_):
    assert client.post("/api/branches", headers=as_("manager"), json={"name": "New", "code": "NEW"}).status_code == 403
    assert client.post("/api/tasks", headers=as_("dancer"), json={"title": "x", "branch_id": world["b1"]}).status_code == 403
    assert client.get("/api/students", headers=as_("dancer")).status_code == 403
    assert client.get("/api/students", headers=as_("reception")).status_code == 200
    assert client.post("/api/branches", headers=as_("owner"), json={"name": "Andheri", "code": "AND"}).status_code == 201


def _task(client, as_, world, assignee="dancer", dept="d1"):
    p = client.post("/api/projects", headers=as_("owner"), json={
        "title": "Sharma Wedding", "category": "wedding", "branch_id": world["b1"], "department_id": world[dept],
        "manager_id": world["head"]}).json()
    t = client.post("/api/tasks", headers=as_("head"), json={
        "title": "Rehearsal", "project_id": p["id"], "assignee_id": world[assignee], "weight": 1,
        "deadline": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()})
    assert t.status_code == 201, t.text
    return p, t.json()


def test_employee_sees_only_own_tasks(client, world, as_):
    _, t = _task(client, as_, world, "dancer")
    assert client.get(f"/api/tasks/{t['id']}", headers=as_("dancer")).status_code == 200
    assert client.get(f"/api/tasks/{t['id']}", headers=as_("dancer2")).status_code == 404
    assert client.get("/api/tasks", headers=as_("dancer2")).json()["total"] == 0


def test_department_head_limited_to_department(client, world, as_):
    r = client.post("/api/tasks", headers=as_("head"), json={"title": "Other dept", "branch_id": world["b1"], "department_id": world["d2"]})
    assert r.status_code == 403


def test_employee_status_moves_restricted(client, world, as_):
    _, t = _task(client, as_, world)
    ok = client.patch(f"/api/tasks/{t['id']}", headers=as_("dancer"), json={"status": "in_progress"})
    assert ok.status_code == 200
    bad = client.patch(f"/api/tasks/{t['id']}", headers=as_("dancer"), json={"status": "approved"})
    assert bad.status_code == 422
    bad = client.patch(f"/api/tasks/{t['id']}", headers=as_("dancer"), json={"title": "renamed"})
    assert bad.status_code == 403
