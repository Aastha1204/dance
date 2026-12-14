import uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.db import SessionLocal
from app.core.permissions import build_principal
from app.models import AttendanceRecord, Profile, StudentBatch
from app.services import attendance

IST = ZoneInfo("Asia/Kolkata")


def _event(world, start, people=(), studio=True, **extra):
    return {"title": "Rehearsal", "category": "wedding_rehearsal", "branch_id": world["b1"], "department_id": world["d1"],
            "start_at": start.isoformat(), "end_at": (start + timedelta(hours=2)).isoformat(),
            "studio_id": world["studio"] if studio else None, "assignee_ids": [world[p] for p in people], **extra}


def test_studio_conflict_never_overwritten(client, world, as_):
    start = datetime(2030, 1, 7, 18, 0, tzinfo=IST)
    assert client.post("/api/events", headers=as_("owner"), json=_event(world, start)).status_code == 201
    clash = client.post("/api/events", headers=as_("owner"), json=_event(world, start + timedelta(minutes=30), allow_employee_conflicts=True))
    assert clash.status_code == 409
    assert clash.json()["detail"]["studio_conflicts"]
    ok = client.post("/api/events", headers=as_("owner"), json=_event(world, start + timedelta(hours=2)))  # back-to-back is fine
    assert ok.status_code == 201


def test_employee_conflict_requires_override(client, world, as_):
    start = datetime(2030, 2, 4, 10, 0, tzinfo=IST)
    client.post("/api/events", headers=as_("owner"), json=_event(world, start, ["dancer"], studio=False))
    r = client.post("/api/events", headers=as_("owner"), json=_event(world, start + timedelta(hours=1), ["dancer"], studio=False))
    assert r.status_code == 409 and r.json()["detail"]["employee_conflicts"]
    r = client.post("/api/events", headers=as_("owner"), json=_event(world, start + timedelta(hours=1), ["dancer"], studio=False,
                                                                     allow_employee_conflicts=True))
    assert r.status_code == 201
    logs = client.get("/api/audit-logs?entity_type=event", headers=as_("owner")).json()["items"]
    assert any(x["action"] == "event.conflict_overridden" for x in logs)


def test_recurring_class_expansion(client, world, as_):
    start = datetime(2030, 3, 4, 18, 0, tzinfo=IST)  # Monday
    body = _event(world, start, category="dance_class", recurrence={"freq": "weekly", "by_weekday": [0, 2], "count": 6})
    body["category"] = "dance_class"
    r = client.post("/api/events", headers=as_("owner"), json=body)
    assert r.status_code == 201 and r.json()["occurrences_created"] == 6
    evs = client.get("/api/events", headers=as_("owner"), params={"start": "2030-03-01T00:00:00+05:30", "end": "2030-04-01T00:00:00+05:30"}).json()
    assert len(evs) == 6
    assert all(datetime.fromisoformat(e["start_at"]).astimezone(IST).hour == 18 for e in evs)


def _principal(db, key, world):
    return build_principal(db, db.get(Profile, uuid.UUID(world[key])), None)


def test_qr_check_in_window_and_duplicates(world):
    with SessionLocal() as db:
        p = _principal(db, "reception", world)
        day = date(2030, 1, 8)
        before = datetime.combine(day, time(17, 0), tzinfo=IST)  # check-in opens 17:30
        try:
            attendance.check_in(db, p, "qr-token-0-abcdef", None, before)
            raise AssertionError("should fail before window")
        except Exception as e:
            assert getattr(e, "status_code", None) == 422
        rec = attendance.check_in(db, p, "qr-token-0-abcdef", None, datetime.combine(day, time(18, 20), tzinfo=IST))
        assert rec.status == "late"  # > start + 10 min
        db.commit()
        try:
            attendance.check_in(db, p, "qr-token-0-abcdef", None, datetime.combine(day, time(18, 25), tzinfo=IST))
            raise AssertionError("duplicate should fail")
        except Exception as e:
            assert getattr(e, "status_code", None) == 409


def test_reconciliation_waits_for_window_close(world):
    org = uuid.UUID(world["org"])
    day = date(2030, 1, 9)
    with SessionLocal() as db:
        p = _principal(db, "reception", world)
        attendance.check_in(db, p, "qr-token-0-abcdef", None, datetime.combine(day, time(17, 55), tzinfo=IST))
        db.commit()
        # 19:40 local: class ended 19:30 but grace (15 min) not over -> nothing marked
        attendance.reconcile(db, org, datetime.combine(day, time(19, 40), tzinfo=IST))
        db.commit()
        assert db.query(AttendanceRecord).filter_by(session_date=day, status="absent").count() == 0
        # 19:50 local: window closed -> the student who did not check in is absent, the present one untouched
        res = attendance.reconcile(db, org, datetime.combine(day, time(19, 50), tzinfo=IST))
        db.commit()
        assert res["marked_absent"] == 1
        rows = {r.student.full_name: r for r in db.query(AttendanceRecord).filter_by(session_date=day)}
        assert rows["Student 0"].status == "present" and rows["Student 1"].status == "absent"
        assert rows["Student 1"].source == "auto_reconcile"
        # idempotent
        assert attendance.reconcile(db, org, datetime.combine(day, time(20, 30), tzinfo=IST))["marked_absent"] == 0


def test_manual_correction_recorded(client, world, as_):
    body = {"batch_id": world["batch"], "student_id": world["students"][1], "session_date": "2030-01-10", "status": "absent"}
    assert client.post("/api/attendance/mark", headers=as_("reception"), json=body).status_code == 200
    body |= {"status": "present", "reason": "Arrived, forgot QR card"}
    assert client.post("/api/attendance/mark", headers=as_("reception"), json=body).json()["status"] == "present"
    corr = client.get("/api/attendance/corrections", headers=as_("reception")).json()["items"]
    assert corr[0]["old_status"] == "absent" and corr[0]["new_status"] == "present" and corr[0]["corrected_by"]


def test_student_registration_validation(client, world, as_):
    minor = {"full_name": "Kid One", "branch_id": world["b1"], "date_of_birth": "2018-05-01", "phone": "+91 9000000000"}
    assert client.post("/api/students", headers=as_("reception"), json=minor).status_code == 422  # parent contact required
    minor["parent_phone"] = "+91 9000000001"
    minor["batch_ids"] = [world["batch"]]
    r = client.post("/api/students", headers=as_("reception"), json=minor)
    assert r.status_code == 201 and r.json()["qr_token"]
    assert client.post("/api/students", headers=as_("manager2"), json=minor | {"full_name": "Xavier"}).status_code == 403


def test_ai_offline_answers_from_data(client, world, as_):
    from tests.test_auth_permissions import _task
    _task(client, as_, world)
    r = client.post("/api/ai/ask", headers=as_("owner"), json={"question": "Which branch has the most pending tasks?"}).json()
    assert r["mode"] == "offline"
    assert "Dombivli" in r["answer"]
    assert {c["tool"] for c in r["tool_calls"]} >= {"get_pending_tasks"}
    # employee asking the same thing only gets their own scope
    r2 = client.post("/api/ai/ask", headers=as_("dancer2"), json={"question": "show pending tasks"}).json()
    assert "Pending tasks: 0" in r2["answer"]
    logs = client.get("/api/ai/logs", headers=as_("owner")).json()
    assert logs["total"] == 2


def test_ai_tool_argument_validation(world):
    from app.services.ai.tools import run_tool
    with SessionLocal() as db:
        p = _principal(db, "owner", world)
        assert "error" in run_tool(db, p, "get_upcoming_deadlines", {"days": 9999})
        assert "error" in run_tool(db, p, "get_pending_tasks", {"branch_name": "Atlantis"})
        assert "error" in run_tool(db, p, "get_pending_tasks", {"unexpected": 1})
        assert "error" in run_tool(db, p, "drop_tables", {})


def test_dashboard_metrics_are_live(client, world, as_):
    from tests.test_auth_permissions import _task
    k0 = client.get("/api/analytics/dashboard", headers=as_("owner")).json()["kpis"]
    _task(client, as_, world)
    k1 = client.get("/api/analytics/dashboard", headers=as_("owner")).json()["kpis"]
    assert k1["pending_tasks"] == k0["pending_tasks"] + 1
    assert k1["active_projects"] == k0["active_projects"] + 1
    assert k1["total_branches"] == 2


def test_reports_export(client, world, as_):
    r = client.get("/api/analytics/export", headers=as_("owner"), params={"report": "branch_performance", "format": "csv"})
    assert r.status_code == 200 and "branch" in r.text.splitlines()[0]
    r = client.get("/api/analytics/export", headers=as_("owner"), params={"report": "attendance", "format": "pdf"})
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
