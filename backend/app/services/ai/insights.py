"""Rule-based business insights generated strictly from live metrics (no LLM, no invented numbers)."""
from sqlalchemy.orm import Session

from app.core.permissions import Principal
from app.services import analytics


def generate(db: Session, p: Principal) -> list[dict]:
    out: list[dict] = []
    perf = analytics.branch_performance(db, p)
    if perf:
        worst = max(perf, key=lambda b: b["overdue_tasks"])
        if worst["overdue_tasks"]:
            out.append({"severity": "critical" if worst["status"] == "critical" else "warning", "title": f"{worst['branch']} is falling behind",
                        "detail": f"{worst['overdue_tasks']} overdue of {worst['pending_tasks']} open tasks.", "link": f"/branches/{worst['branch_id']}"})
        low = [b for b in perf if b["attendance_pct"] is not None and b["attendance_pct"] < 75]
        for b in sorted(low, key=lambda b: b["attendance_pct"])[:2]:
            out.append({"severity": "warning", "title": f"Low attendance at {b['branch']}",
                        "detail": f"{b['attendance_pct']}% attendance over the last 30 days.", "link": "/attendance"})
        best = max(perf, key=lambda b: b["completion_rate"] or 0)
        if best["completion_rate"]:
            out.append({"severity": "success", "title": f"{best['branch']} leads on delivery",
                        "detail": f"{best['completion_rate']}% of tasks approved.", "link": f"/branches/{best['branch_id']}"})
    appr = analytics.pending_approvals(db, p)
    if appr["total"]:
        vids = sum(1 for s in appr["submissions"] if s["has_video"])
        out.append({"severity": "info", "title": f"{appr['total']} submissions awaiting review",
                    "detail": f"{vids} include video proof.", "link": "/submissions"})
    dl = analytics.upcoming_deadlines(db, p, 3)
    if dl["tasks"]:
        out.append({"severity": "warning", "title": f"{len(dl['tasks'])} task deadlines in the next 3 days",
                    "detail": ", ".join(t["title"] for t in dl["tasks"][:3]), "link": "/tasks"})
    for proj in dl["critical_projects"][:2]:
        out.append({"severity": "critical", "title": f"At risk: {proj['title']}",
                    "detail": f"{proj['progress']}% complete, deadline {proj['deadline']}.", "link": f"/projects/{proj['id']}"})
    subs = analytics.employee_submissions(db, p)
    if subs["not_submitted"]:
        out.append({"severity": "info", "title": f"{len(subs['not_submitted'])} employees have not submitted today",
                    "detail": ", ".join(m["employee"] for m in subs["not_submitted"][:4]), "link": "/submissions"})
    rep = analytics.repeated_absences(db, p)
    if rep:
        out.append({"severity": "warning", "title": f"{len(rep)} students with 3+ consecutive absences",
                    "detail": ", ".join(r["student"] for r in rep[:4]), "link": "/attendance"})
    return out
