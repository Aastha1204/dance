"""Scheduled business automations. Called by Celery beat (app/workers/tasks.py) or manually via /api/automation."""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utcnow
from app.core.permissions import build_principal
from app.models import AutomationRule, Event, Membership, Organization, Profile, Role, Task, UserBranchRole
from app.services.event_template import event_whatsapp
from app.services import analytics, attendance
from app.services.notifications import notify, queue_direct_whatsapp
from app.services.progress import add_task_history
from app.services.timeutil import local_now, org_tz

log = logging.getLogger("danceflow.automation")

RULES = {
    "overdue_detection": "Automatic overdue detection",
    "deadline_reminders": "Deadline reminders (24h)",
    "event_reminders": "Event reminders",
    "absence_reconciliation": "Attendance absence reconciliation",
    "membership_expiry": "Membership expiry alerts",
    "daily_summary": "Daily owner summary (WhatsApp + in-app)",
}


def rule_enabled(db: Session, org_id, key: str) -> bool:
    r = db.scalar(select(AutomationRule).where(AutomationRule.organization_id == org_id, AutomationRule.key == key))
    return r.enabled if r else True


def record_run(db: Session, org_id, key: str, result: dict) -> None:
    r = db.scalar(select(AutomationRule).where(AutomationRule.organization_id == org_id, AutomationRule.key == key))
    if not r:
        r = AutomationRule(organization_id=org_id, key=key, name=RULES.get(key, key), config={})
        db.add(r)
    r.last_run_at = utcnow()
    r.last_result = result


def owners(db: Session, org_id) -> list[Profile]:
    return db.scalars(select(Profile).where(Profile.organization_id == org_id, Profile.role == Role.OWNER,
                                            Profile.is_active.is_(True), Profile.deleted_at.is_(None))).all()


def detect_overdue(db: Session, org_id, now: datetime | None = None) -> dict:
    now = now or utcnow()
    tasks = db.scalars(select(Task).where(Task.organization_id == org_id, Task.deleted_at.is_(None), Task.deadline < now,
                                          Task.status.in_(["not_started", "in_progress", "rejected"]))).all()
    for t in tasks:
        t.status = "overdue"
        add_task_history(t, "System", "status_changed", "Marked overdue (deadline passed)")
        notify(db, org_id=org_id, event_type="task_overdue", recipients=[t.assignee_id, t.manager_id],
               title=f"Overdue: {t.title}", body=f"Deadline was {t.deadline.astimezone(org_tz(db, org_id)):%d %b %H:%M}.",
               idem=f"overdue:{t.id}", link=f"/tasks/{t.id}", severity="critical", entity_type="task", entity_id=t.id,
               branch_id=t.branch_id)
    return {"marked_overdue": len(tasks)}


def deadline_reminders(db: Session, org_id, now: datetime | None = None) -> dict:
    now = now or utcnow()
    horizon = now + timedelta(hours=settings.DEADLINE_REMINDER_HOURS)
    tasks = db.scalars(select(Task).where(Task.organization_id == org_id, Task.deleted_at.is_(None), Task.deadline > now,
                                          Task.deadline <= horizon, Task.reminder_sent_at.is_(None),
                                          Task.status.in_(["not_started", "in_progress", "rejected"]))).all()
    tz = org_tz(db, org_id)
    for t in tasks:
        notify(db, org_id=org_id, event_type="deadline_approaching", recipients=[t.assignee_id],
               title=f"Due soon: {t.title}", body=f"Deadline {t.deadline.astimezone(tz):%d %b %H:%M}. Current progress {t.completion_pct}%.",
               idem=f"deadline:{t.id}:{t.deadline.isoformat()}", link=f"/tasks/{t.id}", severity="warning", entity_type="task",
               entity_id=t.id, branch_id=t.branch_id)
        t.reminder_sent_at = now
    return {"reminders_sent": len(tasks)}


def event_reminders(db: Session, org_id, now: datetime | None = None) -> dict:
    now = now or utcnow()
    evs = db.scalars(select(Event).where(Event.organization_id == org_id, Event.deleted_at.is_(None), Event.start_at > now,
                                         Event.start_at <= now + timedelta(hours=24), Event.reminder_sent_at.is_(None),
                                         Event.status.in_(["scheduled", "confirmed"]))).all()
    tz = org_tz(db, org_id)
    for e in evs:
        notify(db, org_id=org_id, event_type="event_scheduled", recipients=[a.profile_id for a in e.assignments],
               title=f"Reminder: {e.title}", body=f"{e.start_at.astimezone(tz):%a %d %b %H:%M} at {e.venue or (e.studio.name if e.studio else e.branch.name)}",
               idem=f"event-reminder:{e.id}:{e.start_at.isoformat()}", link=f"/events/{e.id}", entity_type="event", entity_id=e.id,
               branch_id=e.branch_id,
               **event_whatsapp(e.title, f"{e.start_at.astimezone(tz):%a %d %b, %I:%M %p}", e.venue or e.branch.name))
        e.reminder_sent_at = now
    # second, closer reminder about an hour before the start
    soon = db.scalars(select(Event).where(Event.organization_id == org_id, Event.deleted_at.is_(None), Event.start_at > now,
                                          Event.start_at <= now + timedelta(minutes=75), Event.reminder_hour_sent_at.is_(None),
                                          Event.status.in_(["scheduled", "confirmed"]))).all()
    for e in soon:
        notify(db, org_id=org_id, event_type="event_scheduled", recipients=[a.profile_id for a in e.assignments],
               title=f"Starting soon: {e.title}", body=f"{e.start_at.astimezone(tz):%a %d %b %H:%M} at {e.venue or (e.studio.name if e.studio else e.branch.name)}",
               idem=f"event-reminder-1h:{e.id}:{e.start_at.isoformat()}", link=f"/events/{e.id}", entity_type="event", entity_id=e.id,
               branch_id=e.branch_id,
               **event_whatsapp(e.title, f"{e.start_at.astimezone(tz):%a %d %b, %I:%M %p}", e.venue or e.branch.name))
        e.reminder_hour_sent_at = now
    return {"event_reminders": len(evs), "event_reminders_1h": len(soon)}


def membership_expiry(db: Session, org_id, now: datetime | None = None) -> dict:
    today = local_now(org_tz(db, org_id), now).date()
    expired = db.scalars(select(Membership).where(Membership.organization_id == org_id, Membership.status == "active",
                                                  Membership.end_date < today)).all()
    for m in expired:
        m.status = "expired"
    soon = db.scalars(select(Membership).where(Membership.organization_id == org_id, Membership.status == "active",
                                               Membership.end_date <= today + timedelta(days=7), Membership.expiry_notified_at.is_(None))).all()
    by_branch: dict = {}
    for m in soon:
        by_branch.setdefault(m.branch_id, []).append(m)
        m.expiry_notified_at = utcnow()
    for branch_id, items in by_branch.items():
        desk = db.scalars(select(Profile).join(UserBranchRole, UserBranchRole.profile_id == Profile.id).where(
            UserBranchRole.branch_id == branch_id, UserBranchRole.role.in_([Role.RECEPTIONIST, Role.BRANCH_MANAGER]))).all()
        notify(db, org_id=org_id, event_type="membership_expiring", recipients=desk,
               title=f"{len(items)} membership(s) expiring within 7 days",
               body=", ".join(f"{m.student.full_name} ({m.end_date:%d %b})" for m in items[:10]),
               idem=f"membership-expiry:{branch_id}:{today}", link="/students", severity="warning", branch_id=branch_id)
    return {"expired": len(expired), "expiring_notified": len(soon)}


def build_daily_summary(db: Session, owner: Profile) -> tuple[str, dict]:
    p = build_principal(db, owner, None)
    k = analytics.kpis(db, p)
    perf = analytics.branch_performance(db, p)
    tz = org_tz(db, owner.organization_id)
    today = local_now(tz).date()
    yesterday = today - timedelta(days=1)
    subs = analytics.employee_submissions(db, p, yesterday)
    att = analytics.attendance_summary(db, p, yesterday, yesterday)
    approvals = analytics.pending_approvals(db, p)
    greeting = owner.full_name.split()[0] if owner.full_name else "there"
    lines = [
        f"GOOD MORNING, {greeting.upper()}!",
        f"Today's Operational Summary ({today:%d %b %Y}):",
        f"Active Branches: {sum(1 for b in perf if b['status'] != 'inactive')}",
        f"Today's Events: {k['todays_events']}",
        f"Completed Tasks: {k['completed_tasks']}",
        f"Pending Tasks: {k['pending_tasks']}",
        f"Overdue Tasks: {k['overdue_tasks']}",
        f"Pending Approvals: {k['pending_approvals']}",
    ]
    if att["records"]:
        lines.append(f"Yesterday's Attendance: {att['attendance_pct']}% ({att['present'] + att['late']}/{att['records']})")
    worst = sorted([b for b in perf if b["overdue_tasks"]], key=lambda b: -b["overdue_tasks"])[:2]
    for b in worst:
        lines.append(f"Attention - {b['branch']}: {b['overdue_tasks']} overdue, {b['pending_tasks']} pending")
    for s in subs["submissions"][:3]:
        lines += ["", f"Employee: {s['employee']}", f"Task: {s['task']}", f"Progress: {s['completion_pct']}%",
                  f"Video Submitted: {'Yes' if s['has_video'] else 'No'}", f"Status: {s['status'].replace('_', ' ').title()}"]
    if subs["not_submitted"]:
        lines += ["", "No update yesterday: " + ", ".join(m["employee"] for m in subs["not_submitted"][:5])]
    data = {"kpis": k, "branches": perf, "yesterday_submissions": subs, "attendance_yesterday": att,
            "pending_approvals": approvals["total"]}
    return "\n".join(lines), data


def daily_summary(db: Session, org_id, now: datetime | None = None) -> dict:
    today = local_now(org_tz(db, org_id), now).date()
    sent = 0
    for owner in owners(db, org_id):
        text, _ = build_daily_summary(db, owner)
        notify(db, org_id=org_id, event_type="daily_summary", recipients=[owner], title=f"Daily summary - {today:%d %b}",
               body=text, idem=f"daily-summary:{today}", link="/dashboard")
        if owner.whatsapp_opt_in:
            params = [owner.full_name.split()[0], text[:900]]
            queue_direct_whatsapp(db, org_id, owner, text, idem=f"daily-summary-wa:{today}",
                                  template=settings.WHATSAPP_SUMMARY_TEMPLATE, params=params)
        sent += 1
    return {"owners_notified": sent}


JOBS = {
    "overdue_detection": detect_overdue,
    "deadline_reminders": deadline_reminders,
    "event_reminders": event_reminders,
    "absence_reconciliation": attendance.reconcile,
    "membership_expiry": membership_expiry,
    "daily_summary": daily_summary,
}


def run_job(db: Session, key: str, org_id=None, now: datetime | None = None) -> dict:
    """Run one automation for one org (or all orgs). Commits per organisation."""
    orgs = [org_id] if org_id else list(db.scalars(select(Organization.id)))
    results = {}
    for oid in orgs:
        if not rule_enabled(db, oid, key):
            results[str(oid)] = {"skipped": "disabled"}
            continue
        try:
            res = JOBS[key](db, oid, now)
            record_run(db, oid, key, res)
            db.commit()
            results[str(oid)] = res
        except Exception as exc:  # keep other orgs running
            db.rollback()
            log.exception("automation %s failed for %s", key, oid)
            results[str(oid)] = {"error": str(exc)}
    return results


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
