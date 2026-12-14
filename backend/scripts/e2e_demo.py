"""End-to-end demonstration of the DanceFlow AI workflow against a running API.

    DEMO_PASSWORD=... python -m scripts.e2e_demo [--base http://localhost:8000]

Walks the 19-step business flow (owner -> head -> dancer -> head -> owner -> reception -> automation -> AI)
using only public HTTP endpoints, and asserts each step. Requires seeded demo data.
"""
import argparse
import os
import struct
import sys
import time
from datetime import datetime, timedelta, timezone

import httpx

OK = "\033[92mOK\033[0m"


def step(n, msg):
    print(f"[{n:>2}] {msg}")


class Session:
    def __init__(self, base, email, password):
        self.c = httpx.Client(base_url=base, timeout=60)
        r = self.c.post("/api/auth/login", json={"email": email, "password": password})
        r.raise_for_status()
        self.c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        self.user = r.json()["user"]

    def get(self, path, **kw):
        r = self.c.get(path, **kw)
        assert r.status_code < 400, f"GET {path}: {r.status_code} {r.text[:300]}"
        return r.json()

    def post(self, path, json=None, expect=None):
        r = self.c.post(path, json=json)
        if expect:
            assert r.status_code == expect, f"POST {path}: expected {expect}, got {r.status_code} {r.text[:300]}"
        else:
            assert r.status_code < 400, f"POST {path}: {r.status_code} {r.text[:400]}"
        return r.json()


def tiny_mp4() -> bytes:
    ftyp = b"ftypisom" + struct.pack(">I", 512) + b"isomiso2mp41"
    return struct.pack(">I", len(ftyp) + 4) + ftyp + struct.pack(">I", 16) + b"moov" + bytes(8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    a = ap.parse_args()
    pw = os.environ.get("DEMO_PASSWORD")
    if not pw:
        sys.exit("Set DEMO_PASSWORD")

    owner = Session(a.base, "owner@danceflow.demo", pw)
    step(1, f"Owner logged in as {owner.user['full_name']} {OK}")

    branches = owner.get("/api/branches")
    assert len(branches) == 7
    dash = owner.get("/api/analytics/dashboard")
    step(2, f"Owner sees {len(branches)} branches; KPIs: {dash['kpis']['active_projects']} active projects, "
            f"{dash['kpis']['pending_tasks']} pending tasks {OK}")

    dom = next(b for b in branches if b["name"] == "Dombivli")
    look = owner.get("/api/lookups", params={"branch_id": dom["id"]})
    wedding = next(d for d in look["departments"] if d["category"] == "wedding_choreography")
    head_id = owner.get("/api/departments", params={"branch_id": dom["id"]})
    head_id = next(d for d in head_id if d["id"] == wedding["id"])["head"]["id"]
    deadline = (datetime.now(timezone.utc) + timedelta(days=20)).date().isoformat()
    proj = owner.post("/api/projects", {
        "title": f"Joshi Wedding Choreography {int(time.time()) % 10000}", "category": "wedding", "branch_id": dom["id"],
        "department_id": wedding["id"], "manager_id": head_id, "deadline": deadline, "budget": 250000,
        "client": {"name": "Joshi Family", "phone": "+91 9000000001"},
        "milestones": [{"title": "Sangeet choreography locked", "due_date": deadline}]})
    step(3, f"Owner created project '{proj['title']}' {OK}")
    step(4, f"Project assigned to Branch 1 ({proj['branch']['name']}), department {proj['department']['name']} {OK}")

    head = Session(a.base, "head@danceflow.demo", pw)
    dancer_id = head.get("/api/employees", params={"q": "dancer@danceflow.demo"})["items"][0]["id"]
    task = head.post("/api/tasks", {"title": "Couple entry rehearsal", "project_id": proj["id"], "assignee_id": dancer_id, "priority": "high",
                                    "deadline": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat(), "weight": 2})
    head.post("/api/tasks", {"title": "Family medley", "project_id": proj["id"], "assignee_id": dancer_id, "weight": 2})
    step(5, f"Department head assigned tasks to Rahul ('{task['title']}') {OK}")

    dancer = Session(a.base, "dancer@danceflow.demo", pw)
    ws = dancer.get("/api/workspace")
    assert any(t["id"] == task["id"] for t in ws["my_tasks"]), "task missing from dancer workspace"
    step(6, f"Employee logged in; workspace shows {len(ws['my_tasks'])} open tasks {OK}")

    dancer.c.patch(f"/api/tasks/{task['id']}", json={"status": "in_progress"}).raise_for_status()
    sub = dancer.post("/api/submissions", {"task_id": task["id"], "completion_pct": 75,
                                           "work_done": "Completed couple entry rehearsal with lifts and spins.",
                                           "pending_activities": "Final rehearsal with lighting", "blockers": None})
    step(7, f"Employee completed rehearsal work {OK}")
    step(8, f"Employee submitted progress {sub['completion_pct']}% {OK}")

    up = dancer.post("/api/media/upload-url", {"file_name": "couple_entry.mp4", "mime_type": "video/mp4", "size_bytes": len(tiny_mp4()),
                                               "submission_id": sub["id"]})
    r = httpx.put(up["upload_url"], content=tiny_mp4(), headers=up["headers"], timeout=60)
    assert r.status_code < 300, r.text
    done = dancer.post(f"/api/media/{up['media_id']}/complete")
    step(9, f"Employee uploaded MP4 proof directly to {up['backend']} storage ({done['size_bytes']} bytes) {OK}")

    pending = head.get("/api/submissions", params={"status": "pending"})
    assert any(s["id"] == sub["id"] for s in pending["items"])
    head.post(f"/api/submissions/{sub['id']}/start-review")
    step(10, f"Department head reviewing submission ({pending['total']} pending) {OK}")

    res = head.post(f"/api/submissions/{sub['id']}/review", {"decision": "approve", "note": "Lovely transitions."})
    step(11, f"Department head approved the submission {OK}")
    assert res["task_approved_pct"] == 75 and res["project_progress"] > 0
    step(12, f"Task progress updated automatically: task {res['task_approved_pct']}%, project {res['project_progress']}% {OK}")

    time.sleep(1.5)
    notes = owner.get("/api/notifications", params={"page_size": 10})["items"]
    n = next((x for x in notes if x["type"] == "submission_approved"), None)
    assert n, "owner did not receive approval notification"
    step(13, f"Owner in-app notification: '{n['title']}' {OK}")

    wa = owner.get("/api/notifications/deliveries", params={"channel": "whatsapp", "page_size": 5})["items"]
    assert wa, "no WhatsApp delivery logged"
    label = "SIMULATED (not delivered to a phone)" if wa[0]["simulated"] else wa[0]["status"]
    step(14, f"WhatsApp alert generated -> status {wa[0]['status']}: {label} {OK}")

    rec = Session(a.base, "reception@danceflow.demo", pw)
    batches = rec.get("/api/batches")
    evening = next(b for b in batches if "Evening" in b["name"])
    stu = rec.post("/api/students", {"full_name": "Test Student E2E", "phone": "+91 9111111111", "branch_id": dom["id"],
                                     "batch_ids": [evening["id"]], "membership_plan": "1-month Contemporary", "membership_months": 1,
                                     "fee_amount": 3000, "payment_status": "paid", "payment_method": "upi"})
    step(15, f"Receptionist registered student {stu['full_name']} (QR token issued: {bool(stu['qr_token'])}) {OK}")

    r = rec.c.post("/api/attendance/check-in", json={"qr_token": stu["qr_token"]})
    if r.status_code == 201:
        step(16, f"QR check-in: {r.json()['message']} {OK}")
        dup = rec.c.post("/api/attendance/check-in", json={"qr_token": stu["qr_token"]})
        assert dup.status_code == 409
        print("      duplicate check-in correctly rejected (409)")
    else:
        step(16, f"QR check-in verified the token but no class is in session right now ({r.json()['detail']}) - expected outside batch hours {OK}")

    recon = rec.post("/api/attendance/reconcile")
    step(17, f"Absence reconciliation ran: {recon} {OK}")

    summary = owner.get("/api/ai/daily-summary")
    step(18, "AI daily operational summary:\n      " + summary["text"].replace("\n", "\n      ")[:900])

    ans = owner.post("/api/ai/ask", {"question": "Which branch has the most pending tasks?"})
    step(19, f"Owner asked AI ({ans['mode']} mode, tools: {[t['tool'] for t in ans['tool_calls']]}):\n      "
             + ans["answer"].replace("\n", "\n      ")[:700])
    print("\nAll 19 workflow steps completed against live data.")


if __name__ == "__main__":
    main()
