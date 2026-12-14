"""Permission-scoped business metrics. Used by the dashboard, reports and AI tools.

Every function takes the caller's Principal and only aggregates rows the caller may see.
Nothing here is hardcoded: all numbers come from the database.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.core.permissions import Principal
from app.models import (
    AttendanceRecord,
    AuditLog,
    Branch,
    Department,
    Event,
    MediaFile,
    Membership,
    Payment,
    Profile,
    Project,
    Role,
    Student,
    StudentBatch,
    Task,
    TaskSubmission,
    UserBranchRole,
)
from app.services.timeutil import local_day_bounds, local_now, org_tz

OPEN = ["not_started", "in_progress", "submitted", "under_review", "rejected", "overdue"]


def _today(db: Session, p: Principal) -> tuple[date, object]:
    tz = org_tz(db, p.org_id)
    return local_now(tz).date(), tz


def _branches(db: Session, p: Principal) -> list[Branch]:
    return db.scalars(select(Branch).where(Branch.organization_id == p.org_id, Branch.deleted_at.is_(None),
                                           p.branch_clause(Branch.id)).order_by(Branch.name)).all()


def _attendance_clause(p: Principal):
    if p.role in (Role.OWNER, Role.BRANCH_MANAGER, Role.RECEPTIONIST):
        return [AttendanceRecord.organization_id == p.org_id, p.branch_clause(AttendanceRecord.branch_id)]
    mine = select(StudentBatch.id).where(StudentBatch.instructor_id == p.id)
    return [AttendanceRecord.organization_id == p.org_id, AttendanceRecord.batch_id.in_(mine)]


def kpis(db: Session, p: Principal) -> dict:
    today, tz = _today(db, p)
    d0, d1 = local_day_bounds(tz, today)
    now = datetime.now(timezone.utc)
    task_counts = dict(db.execute(select(Task.status, func.count()).where(*p.tasks_clause()).group_by(Task.status)).all())
    overdue = db.scalar(select(func.count()).select_from(Task).where(
        *p.tasks_clause(), Task.status.in_(OPEN), Task.deadline < now)) or 0
    emp_q = select(func.count()).select_from(Profile).where(*p.profiles_clause(), Profile.is_active.is_(True))
    students = db.scalar(select(func.count()).select_from(Student).where(*p.students_clause(), Student.status == "active")) or 0
    active_projects = db.scalar(select(func.count()).select_from(Project).where(*p.projects_clause(),
                                                                                  Project.status.in_(["planning", "active"]))) or 0
    events_today = db.scalar(select(func.count()).select_from(Event).where(*p.events_clause(), Event.start_at >= d0,
                                                                            Event.start_at < d1, Event.status != "cancelled")) or 0
    pending_approvals = db.scalar(select(func.count()).select_from(TaskSubmission).where(
        *p.submissions_clause(), TaskSubmission.status.in_(["submitted", "under_review"]))) or 0
    return {
        "total_branches": len(_branches(db, p)),
        "total_employees": db.scalar(emp_q) or 0,
        "active_students": students,
        "active_projects": active_projects,
        "todays_events": events_today,
        "completed_tasks": task_counts.get("approved", 0),
        "pending_tasks": sum(task_counts.get(s, 0) for s in OPEN),
        "overdue_tasks": overdue,
        "pending_approvals": pending_approvals,
        "as_of": now.isoformat(),
    }


def attendance_pct_by_branch(db: Session, p: Principal, since: date) -> dict:
    rows = db.execute(
        select(AttendanceRecord.branch_id,
               func.count(),
               func.sum(case((AttendanceRecord.status.in_(["present", "late"]), 1), else_=0)))
        .where(*_attendance_clause(p), AttendanceRecord.session_date >= since)
        .group_by(AttendanceRecord.branch_id)
    ).all()
    return {r[0]: round(100 * (r[2] or 0) / r[1], 1) if r[1] else None for r in rows}


def branch_performance(db: Session, p: Principal, days: int = 30) -> list[dict]:
    today, _ = _today(db, p)
    now = datetime.now(timezone.utc)
    branches = _branches(db, p)
    tasks = db.execute(select(Task.branch_id, Task.status, func.count()).where(*p.tasks_clause())
                       .group_by(Task.branch_id, Task.status)).all()
    overdue = dict(db.execute(select(Task.branch_id, func.count()).where(*p.tasks_clause(), Task.status.in_(OPEN), Task.deadline < now)
                              .group_by(Task.branch_id)).all())
    projects = dict(db.execute(select(Project.branch_id, func.count()).where(*p.projects_clause(), Project.status.in_(["planning", "active"]))
                               .group_by(Project.branch_id)).all())
    emp = dict(db.execute(select(UserBranchRole.branch_id, func.count(func.distinct(UserBranchRole.profile_id)))
                          .where(UserBranchRole.organization_id == p.org_id).group_by(UserBranchRole.branch_id)).all())
    students = dict(db.execute(select(Student.branch_id, func.count()).where(*p.students_clause(), Student.status == "active")
                               .group_by(Student.branch_id)).all())
    att = attendance_pct_by_branch(db, p, today - timedelta(days=days))
    per = defaultdict(lambda: defaultdict(int))
    for bid, st, n in tasks:
        per[bid][st] += n
    out = []
    for b in branches:
        t = per[b.id]
        pending = sum(t[s] for s in OPEN)
        completed = t["approved"]
        od = overdue.get(b.id, 0)
        total = pending + completed
        ratio = od / pending if pending else 0
        status = "critical" if ratio > 0.25 else "attention" if ratio > 0.1 or (att.get(b.id) or 100) < 70 else "on_track"
        if b.status != "active":
            status = "inactive"
        out.append({
            "branch_id": str(b.id), "branch": b.name, "code": b.code, "city": b.city,
            "manager": b.manager.full_name if b.manager else None,
            "employees": emp.get(b.id, 0), "active_students": students.get(b.id, 0),
            "active_projects": projects.get(b.id, 0), "pending_tasks": pending, "completed_tasks": completed,
            "overdue_tasks": od, "completion_rate": round(100 * completed / total, 1) if total else None,
            "attendance_pct": att.get(b.id), "status": status,
        })
    return out


def today_events(db: Session, p: Principal, day: date | None = None) -> list[dict]:
    today, tz = _today(db, p)
    d0, d1 = local_day_bounds(tz, day or today)
    evs = db.scalars(select(Event).where(*p.events_clause(), Event.start_at >= d0, Event.start_at < d1).order_by(Event.start_at)).all()
    return [event_brief(e, tz) for e in evs]


def event_brief(e: Event, tz) -> dict:
    return {"id": str(e.id), "code": e.code, "title": e.title, "category": e.category, "branch": e.branch.name if e.branch else None,
            "department": e.department.name if e.department else None, "venue": e.venue, "status": e.status, "priority": e.priority,
            "start_at": e.start_at.isoformat(), "end_at": e.end_at.isoformat(),
            "local_time": f"{e.start_at.astimezone(tz):%H:%M}-{e.end_at.astimezone(tz):%H:%M}",
            "assigned": [a.profile.full_name for a in e.assignments if a.profile]}


def task_brief(t: Task) -> dict:
    return {"id": str(t.id), "title": t.title, "status": t.status, "priority": t.priority,
            "deadline": t.deadline.isoformat() if t.deadline else None, "completion_pct": t.completion_pct,
            "approved_pct": t.approved_pct, "assignee": t.assignee.full_name if t.assignee else None,
            "project": t.project.title if t.project else None, "branch": t.branch.name if t.branch else None,
            "department": t.department.name if t.department else None}


def pending_tasks(db: Session, p: Principal, branch_id=None, limit: int = 50) -> dict:
    q = select(Task).where(*p.tasks_clause(), Task.status.in_(OPEN))
    if branch_id:
        q = q.where(Task.branch_id == branch_id)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Task.deadline.is_(None), Task.deadline).limit(limit)).all()
    by_branch = db.execute(select(Branch.name, func.count()).join(Task, Task.branch_id == Branch.id)
                           .where(*p.tasks_clause(), Task.status.in_(OPEN)).group_by(Branch.name)
                           .order_by(func.count().desc())).all()
    return {"total": total, "by_branch": [{"branch": n, "pending": c} for n, c in by_branch], "tasks": [task_brief(t) for t in rows]}


def overdue_tasks(db: Session, p: Principal, limit: int = 50) -> dict:
    now = datetime.now(timezone.utc)
    q = select(Task).where(*p.tasks_clause(), Task.status.in_(OPEN), Task.deadline < now)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    rows = db.scalars(q.order_by(Task.deadline).limit(limit)).all()
    return {"total": total, "tasks": [task_brief(t) | {"days_overdue": (now - t.deadline).days} for t in rows]}


def upcoming_deadlines(db: Session, p: Principal, days: int = 7, limit: int = 50) -> dict:
    now = datetime.now(timezone.utc)
    horizon = now + timedelta(days=days)
    tasks = db.scalars(select(Task).where(*p.tasks_clause(), Task.status.in_(OPEN), Task.deadline >= now, Task.deadline <= horizon)
                       .order_by(Task.deadline).limit(limit)).all()
    today = now.date()
    projects = db.scalars(select(Project).where(*p.projects_clause(), Project.status.in_(["planning", "active"]),
                                                Project.deadline >= today, Project.deadline <= horizon.date())
                          .order_by(Project.deadline)).all()
    critical = db.scalars(select(Project).where(*p.projects_clause(), Project.status.in_(["planning", "active"]),
                                                Project.deadline <= (today + timedelta(days=14)), Project.progress < 60)).all()
    return {"window_days": days, "tasks": [task_brief(t) for t in tasks],
            "projects": [project_brief(x) for x in projects], "critical_projects": [project_brief(x) for x in critical]}


def project_brief(x: Project) -> dict:
    today = datetime.now(timezone.utc).date()
    delayed = bool(x.deadline and x.deadline < today and x.progress < 100)
    if x.start_date and x.deadline and x.deadline > x.start_date and not delayed:
        elapsed = (today - x.start_date).days / (x.deadline - x.start_date).days
        delayed = elapsed > 0 and x.progress + 20 < min(elapsed, 1) * 100  # >20 pts behind schedule
    return {"id": str(x.id), "title": x.title, "category": x.category, "status": x.status, "progress": x.progress,
            "branch": x.branch.name if x.branch else None, "department": x.department.name if x.department else None,
            "client": x.client.name if x.client else None, "manager": x.manager.full_name if x.manager else None,
            "deadline": x.deadline.isoformat() if x.deadline else None, "delayed": delayed,
            "budget": float(x.budget) if x.budget is not None else None}


def project_progress(db: Session, p: Principal, category: str | None = None, delayed_only: bool = False, limit: int = 100) -> list[dict]:
    q = select(Project).where(*p.projects_clause(), Project.status != "cancelled")
    if category:
        q = q.where(Project.category == category)
    rows = [project_brief(x) for x in db.scalars(q.order_by(Project.deadline).limit(limit)).all()]
    return [r for r in rows if r["delayed"]] if delayed_only else rows


def submission_brief(s: TaskSubmission) -> dict:
    return {"id": str(s.id), "task": s.task.title if s.task else None, "task_id": str(s.task_id),
            "employee": s.submitter.full_name if s.submitter else None, "completion_pct": s.completion_pct, "status": s.status,
            "work_date": s.work_date.isoformat(), "submitted_at": s.created_at.isoformat(),
            "has_video": any(m.kind == "video" and m.status == "uploaded" for m in s.media),
            "media_count": len([m for m in s.media if m.status == "uploaded"])}


def pending_approvals(db: Session, p: Principal, video_only: bool = False, limit: int = 50) -> dict:
    q = select(TaskSubmission).where(*p.submissions_clause(), TaskSubmission.status.in_(["submitted", "under_review"]))
    if video_only:
        vids = select(MediaFile.submission_id).where(MediaFile.kind == "video", MediaFile.status == "uploaded")
        q = q.where(TaskSubmission.id.in_(vids))
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(TaskSubmission.created_at).limit(limit)).all()
    return {"total": total, "submissions": [submission_brief(s) for s in rows]}


def employee_submissions(db: Session, p: Principal, day: date | None = None) -> dict:
    today, _ = _today(db, p)
    day = day or today
    subs = db.scalars(select(TaskSubmission).where(*p.submissions_clause(), TaskSubmission.work_date == day)
                      .order_by(TaskSubmission.created_at.desc())).all()
    submitted_ids = {s.submitted_by for s in subs}
    # employees with open tasks who have not submitted on that day
    open_assignees = db.execute(select(Task.assignee_id, func.count()).where(*p.tasks_clause(), Task.status.in_(OPEN),
                                                                           Task.assignee_id.is_not(None))
                                .group_by(Task.assignee_id)).all()
    missing = []
    for pid, n in open_assignees:
        if pid not in submitted_ids:
            prof = db.get(Profile, pid)
            if prof and prof.role == Role.EMPLOYEE and prof.is_active:
                missing.append({"employee": prof.full_name, "open_tasks": n,
                                "branch": db.get(Branch, prof.primary_branch_id).name if prof.primary_branch_id else None})
    return {"date": day.isoformat(), "submissions": [submission_brief(s) for s in subs],
            "not_submitted": sorted(missing, key=lambda m: -m["open_tasks"])}


def attendance_summary(db: Session, p: Principal, start: date | None = None, end: date | None = None,
                       batch_id=None, branch_id=None) -> dict:
    today, _ = _today(db, p)
    start = start or today
    end = end or today
    where = [*_attendance_clause(p), AttendanceRecord.session_date >= start, AttendanceRecord.session_date <= end]
    if batch_id:
        where.append(AttendanceRecord.batch_id == batch_id)
    if branch_id:
        where.append(AttendanceRecord.branch_id == branch_id)
    totals = dict(db.execute(select(AttendanceRecord.status, func.count()).where(*where).group_by(AttendanceRecord.status)).all())
    n = sum(totals.values())
    attended = totals.get("present", 0) + totals.get("late", 0)
    daily = db.execute(select(AttendanceRecord.session_date, AttendanceRecord.status, func.count()).where(*where)
                       .group_by(AttendanceRecord.session_date, AttendanceRecord.status)).all()
    series = defaultdict(lambda: {"present": 0, "late": 0, "absent": 0})
    for d, st, c in daily:
        series[d.isoformat()][st] = c
    by_branch = db.execute(select(Branch.name, func.count(),
                                  func.sum(case((AttendanceRecord.status.in_(["present", "late"]), 1), else_=0)))
                           .join(Branch, Branch.id == AttendanceRecord.branch_id).where(*where).group_by(Branch.name)).all()
    by_batch = db.execute(select(StudentBatch.name, Branch.name, func.count(),
                                 func.sum(case((AttendanceRecord.status.in_(["present", "late"]), 1), else_=0)))
                          .join(StudentBatch, StudentBatch.id == AttendanceRecord.batch_id)
                          .join(Branch, Branch.id == AttendanceRecord.branch_id).where(*where)
                          .group_by(StudentBatch.name, Branch.name)).all()
    return {
        "from": start.isoformat(), "to": end.isoformat(), "records": n,
        "present": totals.get("present", 0), "late": totals.get("late", 0), "absent": totals.get("absent", 0),
        "attendance_pct": round(100 * attended / n, 1) if n else None,
        "daily": [{"date": k, **v} for k, v in sorted(series.items())],
        "by_branch": [{"branch": b, "records": c, "attendance_pct": round(100 * (a or 0) / c, 1) if c else None} for b, c, a in by_branch],
        "by_batch": [{"batch": bn, "branch": br, "records": c, "attendance_pct": round(100 * (a or 0) / c, 1) if c else None}
                     for bn, br, c, a in by_batch],
    }


def absent_students(db: Session, p: Principal, day: date | None = None, batch_query: str | None = None, part_of_day: str | None = None) -> dict:
    today, _ = _today(db, p)
    day = day or today
    q = select(AttendanceRecord).where(*_attendance_clause(p), AttendanceRecord.session_date == day, AttendanceRecord.status == "absent")
    rows = db.scalars(q).all()
    out = []
    for r in rows:
        b = r.batch
        if batch_query and batch_query.lower() not in b.name.lower():
            continue
        if part_of_day == "morning" and b.start_time.hour >= 12:
            continue
        if part_of_day == "afternoon" and not (12 <= b.start_time.hour < 16):
            continue
        if part_of_day == "evening" and b.start_time.hour < 16:
            continue
        out.append({"student": r.student.full_name, "batch": b.name, "batch_time": f"{b.start_time:%H:%M}", "source": r.source,
                    "phone": r.student.phone or r.student.parent_phone})
    return {"date": day.isoformat(), "filter": {"batch": batch_query, "part_of_day": part_of_day}, "count": len(out), "students": out}


def low_attendance_students(db: Session, p: Principal, days: int = 30, threshold: float = 60.0) -> dict:
    today, _ = _today(db, p)
    since = today - timedelta(days=days)
    rows = db.execute(select(AttendanceRecord.student_id, func.count(),
                             func.sum(case((AttendanceRecord.status.in_(["present", "late"]), 1), else_=0)))
                      .where(*_attendance_clause(p), AttendanceRecord.session_date >= since)
                      .group_by(AttendanceRecord.student_id)).all()
    out = []
    for sid, n, attended in rows:
        pct = round(100 * (attended or 0) / n, 1) if n else 0
        if n >= 3 and pct < threshold:
            s = db.get(Student, sid)
            out.append({"student": s.full_name, "branch": s.branch.name if s.branch else None, "sessions": n,
                        "attended": int(attended or 0), "attendance_pct": pct, "phone": s.phone or s.parent_phone})
    return {"days": days, "threshold_pct": threshold, "count": len(out), "students": sorted(out, key=lambda x: x["attendance_pct"])}


def repeated_absences(db: Session, p: Principal, days: int = 14, min_consecutive: int = 3) -> list[dict]:
    today, _ = _today(db, p)
    rows = db.scalars(select(AttendanceRecord).where(*_attendance_clause(p), AttendanceRecord.session_date >= today - timedelta(days=days))
                      .order_by(AttendanceRecord.student_id, AttendanceRecord.session_date)).all()
    streak, best, names = defaultdict(int), defaultdict(int), {}
    for r in rows:
        names[r.student_id] = (r.student.full_name, r.batch.name)
        streak[r.student_id] = streak[r.student_id] + 1 if r.status == "absent" else 0
        best[r.student_id] = max(best[r.student_id], streak[r.student_id])
    return [{"student": names[s][0], "batch": names[s][1], "consecutive_absences": n} for s, n in best.items() if n >= min_consecutive]


def expiring_memberships(db: Session, p: Principal, days: int = 14) -> dict:
    today, _ = _today(db, p)
    where = [Membership.organization_id == p.org_id, p.branch_clause(Membership.branch_id), Membership.status == "active",
             Membership.end_date >= today, Membership.end_date <= today + timedelta(days=days)]
    if p.role not in (Role.OWNER, Role.BRANCH_MANAGER, Role.RECEPTIONIST):
        return {"days": days, "count": 0, "memberships": []}
    rows = db.scalars(select(Membership).where(*where).order_by(Membership.end_date)).all()
    return {"days": days, "count": len(rows), "memberships": [
        {"student": m.student.full_name, "student_id": str(m.student_id), "plan": m.plan_name, "end_date": m.end_date.isoformat(), "days_left": (m.end_date - today).days,
         "phone": m.student.phone or m.student.parent_phone} for m in rows]}


def recent_activity(db: Session, p: Principal, limit: int = 30) -> list[dict]:
    q = select(AuditLog).where(AuditLog.organization_id == p.org_id)
    if not p.is_owner or p.selected_branch_id:
        ids = p.effective_branch_ids() or set()
        q = q.where(AuditLog.branch_id.in_(ids) | (AuditLog.actor_id == p.id))
    rows = db.scalars(q.order_by(AuditLog.created_at.desc()).limit(limit)).all()
    actors = {a.id: a.full_name for a in db.scalars(select(Profile).where(Profile.id.in_({r.actor_id for r in rows if r.actor_id})))}
    return [{"id": str(r.id), "at": r.created_at.isoformat(), "actor": actors.get(r.actor_id, "System"), "action": r.action,
             "entity_type": r.entity_type, "entity_id": str(r.entity_id) if r.entity_id else None, "summary": r.summary} for r in rows]


def employee_productivity(db: Session, p: Principal, start: date, end: date) -> list[dict]:
    s0 = datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)
    s1 = datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    tasks = db.execute(select(Task.assignee_id, Task.status, func.count()).where(*p.tasks_clause(), Task.assignee_id.is_not(None))
                       .group_by(Task.assignee_id, Task.status)).all()
    subs = dict(db.execute(select(TaskSubmission.submitted_by, func.count()).where(*p.submissions_clause(),
                                                                                  TaskSubmission.created_at >= s0, TaskSubmission.created_at < s1)
                           .group_by(TaskSubmission.submitted_by)).all())
    approved = dict(db.execute(select(TaskSubmission.submitted_by, func.count()).where(*p.submissions_clause(),
                                                                                      TaskSubmission.status == "approved",
                                                                                      TaskSubmission.reviewed_at >= s0, TaskSubmission.reviewed_at < s1)
                               .group_by(TaskSubmission.submitted_by)).all())
    per = defaultdict(lambda: defaultdict(int))
    for pid, st, n in tasks:
        per[pid][st] += n
    out = []
    for pid, counts in per.items():
        prof = db.get(Profile, pid)
        if not prof:
            continue
        total = sum(counts.values())
        out.append({"employee": prof.full_name, "role": prof.role, "job_title": prof.job_title, "assigned_tasks": total,
                    "approved_tasks": counts["approved"], "open_tasks": sum(counts[s] for s in OPEN), "overdue_tasks": counts["overdue"],
                    "submissions": subs.get(pid, 0), "approved_submissions": approved.get(pid, 0),
                    "completion_rate": round(100 * counts["approved"] / total, 1) if total else None})
    return sorted(out, key=lambda r: -(r["completion_rate"] or 0))


def department_performance(db: Session, p: Principal) -> list[dict]:
    rows = db.execute(select(Department.name, Branch.name, Task.status, func.count())
                      .join(Department, Department.id == Task.department_id).join(Branch, Branch.id == Task.branch_id)
                      .where(*p.tasks_clause()).group_by(Department.name, Branch.name, Task.status)).all()
    per = defaultdict(lambda: defaultdict(int))
    for dn, bn, st, n in rows:
        per[(dn, bn)][st] += n
    out = []
    for (dn, bn), c in per.items():
        total = sum(c.values())
        out.append({"department": dn, "branch": bn, "tasks": total, "approved": c["approved"], "open": sum(c[s] for s in OPEN),
                    "overdue": c["overdue"], "completion_rate": round(100 * c["approved"] / total, 1) if total else None})
    return sorted(out, key=lambda r: (r["branch"], r["department"]))


def finance_summary(db: Session, p: Principal, start: date, end: date) -> dict:
    if p.role not in (Role.OWNER, Role.BRANCH_MANAGER, Role.RECEPTIONIST):
        return {"income": 0, "expense": 0, "net": 0, "monthly": [], "by_category": []}
    where = [Payment.organization_id == p.org_id, p.branch_clause(Payment.branch_id), Payment.status == "paid",
             Payment.paid_on >= start, Payment.paid_on <= end]
    rows = db.scalars(select(Payment).where(*where)).all()
    monthly = defaultdict(lambda: {"income": 0.0, "expense": 0.0})
    cats = defaultdict(float)
    for r in rows:
        monthly[r.paid_on.strftime("%Y-%m")][r.direction] += float(r.amount)
        cats[(r.direction, r.category)] += float(r.amount)
    inc = sum(v["income"] for v in monthly.values())
    exp = sum(v["expense"] for v in monthly.values())
    pending_fees = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.organization_id == p.org_id, p.branch_clause(Payment.branch_id), Payment.status.in_(["pending", "overdue"]),
        Payment.direction == "income")) or 0
    return {"from": start.isoformat(), "to": end.isoformat(), "income": round(inc, 2), "expense": round(exp, 2),
            "net": round(inc - exp, 2), "pending_fees": float(pending_fees),
            "monthly": [{"month": k, **v} for k, v in sorted(monthly.items())],
            "by_category": [{"direction": d, "category": c, "amount": round(a, 2)} for (d, c), a in sorted(cats.items())]}


def membership_status(db: Session, p: Principal) -> dict:
    today, _ = _today(db, p)
    rows = db.execute(select(Membership.status, func.count()).where(Membership.organization_id == p.org_id,
                                                                    p.branch_clause(Membership.branch_id)).group_by(Membership.status)).all()
    expiring = db.scalar(select(func.count()).select_from(Membership).where(
        Membership.organization_id == p.org_id, p.branch_clause(Membership.branch_id), Membership.status == "active",
        Membership.end_date <= today + timedelta(days=14))) or 0
    return {"by_status": dict(rows), "expiring_14_days": expiring}


def event_stats(db: Session, p: Principal, start: date, end: date) -> dict:
    s0 = datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)
    s1 = datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    where = [*p.events_clause(), Event.start_at >= s0, Event.start_at < s1]
    by_cat = db.execute(select(Event.category, func.count()).where(*where).group_by(Event.category)).all()
    by_status = db.execute(select(Event.status, func.count()).where(*where).group_by(Event.status)).all()
    budget = db.scalar(select(func.coalesce(func.sum(Event.budget), 0)).where(*where, Event.status != "cancelled")) or 0
    return {"by_category": dict(by_cat), "by_status": dict(by_status), "total_budget": float(budget)}
