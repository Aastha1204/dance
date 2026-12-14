import hashlib
import hmac
import json
import struct

from app.core.db import SessionLocal
from app.models import NotificationLog
from tests.test_auth_permissions import _task


def mp4() -> bytes:
    ftyp = b"ftypisom" + struct.pack(">I", 512) + b"isomiso2mp41"
    return struct.pack(">I", len(ftyp) + 4) + ftyp + b"\x00" * 64


def test_submission_approval_updates_progress_and_notifies(client, world, as_):
    project, t = _task(client, as_, world)
    # second task so project progress is a weighted mean
    client.post("/api/tasks", headers=as_("head"), json={"title": "Final rehearsal", "project_id": project["id"],
                                                         "assignee_id": world["dancer"], "weight": 1})
    sub = client.post("/api/submissions", headers=as_("dancer"), json={
        "task_id": t["id"], "work_done": "Rehearsed the couple entry", "completion_pct": 75, "pending_activities": "Final run"})
    assert sub.status_code == 201, sub.text
    sub = sub.json()
    # duplicate pending submission is rejected
    assert client.post("/api/submissions", headers=as_("dancer"), json={"task_id": t["id"], "work_done": "again", "completion_pct": 80}).status_code == 409
    # another employee cannot submit for this task
    assert client.post("/api/submissions", headers=as_("dancer2"), json={"task_id": t["id"], "work_done": "x x", "completion_pct": 10}).status_code == 404

    # direct-to-storage MP4 upload via signed URL
    up = client.post("/api/media/upload-url", headers=as_("dancer"), json={
        "file_name": "proof.mp4", "mime_type": "video/mp4", "size_bytes": len(mp4()), "submission_id": sub["id"]}).json()
    path = up["upload_url"].split("8000", 1)[1] if "8000" in up["upload_url"] else up["upload_url"]
    assert client.put(path, content=mp4(), headers={"Content-Type": "video/mp4"}).status_code == 200
    done = client.post(f"/api/media/{up['media_id']}/complete", headers=as_("dancer")).json()
    assert done["status"] == "uploaded"

    # the submitter cannot approve their own work; head reviews
    r = client.post(f"/api/submissions/{sub['id']}/review", headers=as_("head"), json={"decision": "approve", "note": "Great"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["task_approved_pct"] == 75 and body["task_status"] == "in_progress"
    assert body["project_progress"] == 37.5  # (75 + 0) / 2
    # second review is rejected
    assert client.post(f"/api/submissions/{sub['id']}/review", headers=as_("head"), json={"decision": "approve"}).status_code == 409

    notes = client.get("/api/notifications", headers=as_("owner")).json()["items"]
    assert any(n["type"] == "submission_approved" for n in notes)
    with SessionLocal() as db:
        wa = db.query(NotificationLog).filter_by(channel="whatsapp", recipient_id=__import__("uuid").UUID(world["owner"])).all()
        assert wa and all(x.status == "simulated" for x in wa)  # never "delivered" without credentials


def test_reject_requires_note(client, world, as_):
    _, t = _task(client, as_, world)
    sub = client.post("/api/submissions", headers=as_("dancer"), json={"task_id": t["id"], "work_done": "Some work", "completion_pct": 30}).json()
    assert client.post(f"/api/submissions/{sub['id']}/review", headers=as_("head"), json={"decision": "reject"}).status_code == 422
    r = client.post(f"/api/submissions/{sub['id']}/review", headers=as_("head"), json={"decision": "reject", "note": "Redo the lifts"})
    assert r.json()["task_status"] == "rejected"


def test_upload_validation(client, world, as_):
    _, t = _task(client, as_, world)
    h = as_("dancer")
    bad_type = client.post("/api/media/upload-url", headers=h, json={"file_name": "x.mov", "mime_type": "video/quicktime", "size_bytes": 10, "task_id": t["id"]})
    assert bad_type.status_code == 415
    too_big = client.post("/api/media/upload-url", headers=h, json={"file_name": "x.mp4", "mime_type": "video/mp4", "size_bytes": 10**12, "task_id": t["id"]})
    assert too_big.status_code == 413
    up = client.post("/api/media/upload-url", headers=h, json={"file_name": "fake.mp4", "mime_type": "video/mp4", "size_bytes": 20, "task_id": t["id"]}).json()
    path = up["upload_url"].split("8000", 1)[1]
    assert client.put(path, content=b"not really a video!!", headers={"Content-Type": "video/mp4"}).status_code == 415
    assert client.put(path.replace("token=", "token=x"), content=mp4(), headers={"Content-Type": "video/mp4"}).status_code == 403


def test_whatsapp_webhook_security(client, world):
    assert client.get("/api/integrations/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope",
                                                                     "hub.challenge": "42"}).status_code == 403
    ok = client.get("/api/integrations/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"})
    assert ok.text == "42"
    payload = json.dumps({"entry": []}).encode()
    assert client.post("/api/integrations/whatsapp/webhook", content=payload, headers={"x-hub-signature-256": "sha256=bad"}).status_code == 401
    sig = "sha256=" + hmac.new(b"whsecret", payload, hashlib.sha256).hexdigest()
    assert client.post("/api/integrations/whatsapp/webhook", content=payload, headers={"x-hub-signature-256": sig}).status_code == 200


def test_notification_idempotency(client, world):
    import uuid

    from app.services.notifications import notify
    with SessionLocal() as db:
        for _ in range(3):
            notify(db, org_id=uuid.UUID(world["org"]), event_type="task_overdue", recipients=[uuid.UUID(world["dancer"])],
                   title="Overdue", body="x", idem="same-trigger")
            db.commit()
        from app.models import Notification
        assert db.query(Notification).filter(Notification.idempotency_key.like("same-trigger%")).count() == 1
        assert db.query(NotificationLog).filter(NotificationLog.idempotency_key.like("same-trigger%")).count() == 1


def test_overdue_detection(client, world, as_):
    from datetime import datetime, timedelta, timezone

    from app.services import automation
    _, t = _task(client, as_, world)
    client.patch(f"/api/tasks/{t['id']}", headers=as_("head"), json={"deadline": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()})
    with SessionLocal() as db:
        res = automation.run_job(db, "overdue_detection", __import__("uuid").UUID(world["org"]))
    assert res[world["org"]]["marked_overdue"] == 1
    assert client.get(f"/api/tasks/{t['id']}", headers=as_("head")).json()["status"] == "overdue"


def test_beat_schedule_points_at_real_tasks_and_rules(world):
    """Every beat entry must reference a registered Celery task and (for automation.run) a real rule, and run clean."""
    from app.services import automation
    from app.workers.celery_app import celery_app
    from app.workers import tasks  # noqa: F401 - registers tasks

    sched = celery_app.conf.beat_schedule
    assert sched, "beat schedule is empty"
    for name, entry in sched.items():
        assert entry["task"] in celery_app.tasks, f"{name}: unknown task {entry['task']}"
        if entry["task"] == "automation.run":
            assert entry["args"][0] in automation.RULES, f"{name}: unknown rule {entry['args'][0]}"
            res = celery_app.tasks[entry["task"]].apply(args=entry["args"]).get()
            assert isinstance(res, dict)
    assert set(automation.RULES) <= {e["args"][0] for e in sched.values() if e["task"] == "automation.run"}, "a rule has no schedule"
    celery_app.tasks["notifications.sweep"].apply().get()


def test_whatsapp_handoff_is_unconfirmed_and_scoped(client, world, as_):
    import uuid
    from sqlalchemy import select
    from app.core.db import SessionLocal
    from app.models import NotificationLog

    with SessionLocal() as db:
        log = NotificationLog(organization_id=uuid.UUID(world["org"]), recipient_id=uuid.UUID(world["owner"]), channel="whatsapp", to_address="+919800000000",
                              message="hi", status="simulated", provider="simulator", idempotency_key="handoff-test")
        db.add(log)
        db.commit()
        lid = str(log.id)
        lid_u = log.id
    # someone else cannot touch it
    assert client.post(f"/api/notifications/deliveries/{lid}/handoff", headers=as_("dancer")).status_code == 404
    r = client.post(f"/api/notifications/deliveries/{lid}/handoff", headers=as_("owner"))
    assert r.status_code == 200 and r.json()["status"] == "handed_off"
    assert r.json()["simulated"] is True  # still never reported as delivered
    with SessionLocal() as db:
        assert db.scalar(select(NotificationLog.status).where(NotificationLog.id == lid_u)) == "handed_off"
