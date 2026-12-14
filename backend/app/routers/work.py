"""Projects, tasks (Kanban), comments, submissions and the approval workflow."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.db import get_db, utcnow
from app.core.deps import MANAGER_ROLES, get_principal, require_roles
from app.core.permissions import Principal
from app.models import (
    AuditLog,
    Client,
    Department,
    MediaFile,
    Profile,
    Project,
    ProjectMember,
    ProjectMilestone,
    Role,
    Task,
    TaskAssignment,
    TaskComment,
    TaskSubmission,
)
from app.routers._common import PageParams, client_ip, get_or_404, paginate
from app.schemas import ser
from app.schemas.inputs import (
    CommentIn,
    MemberIn,
    MilestoneIn,
    ProjectIn,
    ProjectPatch,
    ReviewIn,
    SubmissionIn,
    TaskIn,
    TaskPatch,
)
from app.services.audit import audit, snapshot
from app.services.automation import owners
from app.services.notifications import notify
from app.services.progress import add_task_history, recompute_project_progress
from app.services.storage import create_download_url
from app.services.timeutil import ensure_aware, local_now, org_tz

router = APIRouter(prefix="/api", tags=["projects & tasks"])
MANAGERS = require_roles(*MANAGER_ROLES)


def _project(db: Session, p: Principal, project_id: uuid.UUID) -> Project:
    x = db.scalar(select(Project).where(Project.id == project_id, *p.projects_clause()))
    if not x:
        raise HTTPException(404, "Project not found")
    return x


# ================================================================ projects
@router.get("/projects")
def list_projects(status: str | None = None, category: str | None = None, branch_id: uuid.UUID | None = None,
                  department_id: uuid.UUID | None = None, q: str | None = None, params: PageParams = Depends(),
                  p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    query = select(Project).where(*p.projects_clause())
    for col, val in ((Project.status, status), (Project.category, category), (Project.branch_id, branch_id), (Project.department_id, department_id)):
        if val:
            query = query.where(col == val)
    if q:
        query = query.where(Project.title.ilike(f"%{q}%"))
    from app.services.analytics import project_brief
    return paginate(db, query.order_by(Project.deadline.is_(None), Project.deadline), params,
                    lambda x: ser.project(x) | {"delayed": project_brief(x)["delayed"], "members": len(x.members)})


@router.get("/projects/{project_id}")
def get_project(project_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    x = _project(db, p, project_id)
    tasks = db.scalars(select(Task).where(Task.project_id == x.id, *p.tasks_clause()).order_by(Task.deadline)).all()
    history = db.scalars(select(AuditLog).where(AuditLog.organization_id == p.org_id,
                                                or_(AuditLog.entity_id == x.id,
                                                    AuditLog.entity_id.in_(select(Task.id).where(Task.project_id == x.id))))
                         .order_by(AuditLog.created_at.desc()).limit(50)).all()
    actors = {a.id: a.full_name for a in db.scalars(select(Profile).where(Profile.id.in_({h.actor_id for h in history if h.actor_id})))}
    from app.services.analytics import project_brief
    return ser.project(x) | {
        "delayed": project_brief(x)["delayed"],
        "members": [{"id": str(m.profile_id), "name": m.profile.full_name, "role": m.role, "job_title": m.profile.job_title} for m in x.members],
        "milestones": [{"id": str(m.id), "title": m.title, "due_date": m.due_date.isoformat() if m.due_date else None, "status": m.status}
                       for m in x.milestones],
        "tasks": [ser.task(t) for t in tasks],
        "history": [{"at": h.created_at.isoformat(), "actor": actors.get(h.actor_id, "System"), "action": h.action, "summary": h.summary} for h in history],
        "can_edit": p.can_manage(x.branch_id, x.department_id),
    }


@router.post("/projects", status_code=201)
def create_project(body: ProjectIn, request: Request, p: Principal = Depends(MANAGERS), db: Session = Depends(get_db)):
    p.ensure_manage(body.branch_id, body.department_id)
    if body.department_id:
        d = get_or_404(db, Department, body.department_id, p.org_id, "Department")
        if d.branch_id != body.branch_id:
            raise HTTPException(422, "Department does not belong to the selected branch")
    client_id = body.client_id
    if body.client and not client_id:
        c = Client(organization_id=p.org_id, **body.client.model_dump())
        db.add(c)
        db.flush()
        client_id = c.id
    manager_id = body.manager_id or p.id
    data = body.model_dump(exclude={"client", "member_ids", "milestones", "client_id", "manager_id"})
    x = Project(organization_id=p.org_id, client_id=client_id, manager_id=manager_id, created_by=p.id, **data)
    db.add(x)
    db.flush()
    for pid in {*body.member_ids, manager_id}:
        get_or_404(db, Profile, pid, p.org_id, "Member")
        db.add(ProjectMember(organization_id=p.org_id, project_id=x.id, profile_id=pid, role="manager" if pid == manager_id else "member"))
    for m in body.milestones:
        db.add(ProjectMilestone(organization_id=p.org_id, project_id=x.id, **m.model_dump()))
    audit(db, p.org_id, p.id, "project.created", "project", x.id, branch_id=x.branch_id, summary=x.title, ip=client_ip(request))
    heads = []
    if x.department_id:
        d = db.get(Department, x.department_id)
        heads = [d.head_id] if d and d.head_id else []
    notify(db, org_id=p.org_id, event_type="project_created", recipients=[*heads, *body.member_ids, *[o.id for o in owners(db, p.org_id)]],
           title=f"New project: {x.title}", body=f"{x.category.replace('_', ' ').title()} project created by {p.profile.full_name}.",
           idem=f"project-created:{x.id}", link=f"/projects/{x.id}", entity_type="project", entity_id=x.id, branch_id=x.branch_id)
    db.commit()
    db.refresh(x)
    return ser.project(x)


@router.patch("/projects/{project_id}")
def update_project(project_id: uuid.UUID, body: ProjectPatch, p: Principal = Depends(MANAGERS), db: Session = Depends(get_db)):
    x = _project(db, p, project_id)
    p.ensure_manage(x.branch_id, x.department_id)
    data = body.model_dump(exclude_unset=True)
    before = snapshot(x, list(data))
    for k, v in data.items():
        setattr(x, k, v)
    audit(db, p.org_id, p.id, "project.updated", "project", x.id, branch_id=x.branch_id, before=before, after=data)
    db.commit()
    return ser.project(x)


@router.delete("/projects/{project_id}")
def delete_project(project_id: uuid.UUID, p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER)), db: Session = Depends(get_db)):
    x = _project(db, p, project_id)
    p.ensure_manage(x.branch_id)
    x.deleted_at = utcnow()
    for t in db.scalars(select(Task).where(Task.project_id == x.id, Task.deleted_at.is_(None))):
        t.deleted_at = utcnow()
    audit(db, p.org_id, p.id, "project.deleted", "project", x.id, branch_id=x.branch_id, summary=x.title)
    db.commit()
    return {"ok": True}


@router.post("/projects/{project_id}/members", status_code=201)
def add_member(project_id: uuid.UUID, body: MemberIn, p: Principal = Depends(MANAGERS), db: Session = Depends(get_db)):
    x = _project(db, p, project_id)
    p.ensure_manage(x.branch_id, x.department_id)
    prof = get_or_404(db, Profile, body.profile_id, p.org_id, "Employee")
    if not db.scalar(select(ProjectMember.id).where(ProjectMember.project_id == x.id, ProjectMember.profile_id == prof.id)):
        db.add(ProjectMember(organization_id=p.org_id, project_id=x.id, profile_id=prof.id, role=body.role))
        audit(db, p.org_id, p.id, "project.member_added", "project", x.id, branch_id=x.branch_id, summary=prof.full_name)
    db.commit()
    return {"ok": True}


@router.delete("/projects/{project_id}/members/{profile_id}")
def remove_member(project_id: uuid.UUID, profile_id: uuid.UUID, p: Principal = Depends(MANAGERS), db: Session = Depends(get_db)):
    x = _project(db, p, project_id)
    p.ensure_manage(x.branch_id, x.department_id)
    m = db.scalar(select(ProjectMember).where(ProjectMember.project_id == x.id, ProjectMember.profile_id == profile_id))
    if m:
        db.delete(m)
        audit(db, p.org_id, p.id, "project.member_removed", "project", x.id, branch_id=x.branch_id, summary=str(profile_id))
    db.commit()
    return {"ok": True}


@router.post("/projects/{project_id}/milestones", status_code=201)
def add_milestone(project_id: uuid.UUID, body: MilestoneIn, p: Principal = Depends(MANAGERS), db: Session = Depends(get_db)):
    x = _project(db, p, project_id)
    p.ensure_manage(x.branch_id, x.department_id)
    m = ProjectMilestone(organization_id=p.org_id, project_id=x.id, **body.model_dump())
    db.add(m)
    db.commit()
    return {"id": str(m.id), "title": m.title, "status": m.status, "due_date": m.due_date.isoformat() if m.due_date else None}


@router.patch("/projects/{project_id}/milestones/{milestone_id}")
def update_milestone(project_id: uuid.UUID, milestone_id: uuid.UUID, body: MilestoneIn, p: Principal = Depends(MANAGERS),
                     db: Session = Depends(get_db)):
    x = _project(db, p, project_id)
    p.ensure_manage(x.branch_id, x.department_id)
    m = db.get(ProjectMilestone, milestone_id)
    if not m or m.project_id != x.id:
        raise HTTPException(404, "Milestone not found")
    for k, v in body.model_dump().items():
        setattr(m, k, v)
    m.completed_at = utcnow() if body.status == "done" else None
    audit(db, p.org_id, p.id, "project.milestone_updated", "project", x.id, branch_id=x.branch_id, summary=f"{m.title}: {m.status}")
    db.commit()
    return {"ok": True}


# ================================================================ tasks
BOARD_COLUMNS = ["not_started", "in_progress", "submitted", "under_review", "approved", "rejected", "overdue"]


@router.get("/tasks")
def list_tasks(
    view: str = "list", status: str | None = None, project_id: uuid.UUID | None = None, branch_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None, assignee_id: uuid.UUID | None = None, priority: str | None = None,
    due: str | None = None, mine: bool = False, q: str | None = None, params: PageParams = Depends(),
    p: Principal = Depends(get_principal), db: Session = Depends(get_db),
):
    query = select(Task).where(*p.tasks_clause())
    for col, val in ((Task.status, status), (Task.project_id, project_id), (Task.branch_id, branch_id),
                     (Task.department_id, department_id), (Task.assignee_id, assignee_id), (Task.priority, priority)):
        if val:
            query = query.where(col == val)
    if mine:
        query = query.where(Task.assignee_id == p.id)
    if q:
        query = query.where(Task.title.ilike(f"%{q}%"))
    now = utcnow()
    if due == "overdue":
        query = query.where(Task.deadline < now, Task.status != "approved")
    elif due in ("today", "week"):
        from datetime import timedelta
        tz = org_tz(db, p.org_id)
        from app.services.timeutil import local_day_bounds
        d0, d1 = local_day_bounds(tz, local_now(tz).date())
        query = query.where(Task.deadline >= (now if due == "week" else d0), Task.deadline < (d1 if due == "today" else now + timedelta(days=7)))
    if view == "board":
        rows = db.scalars(query.order_by(Task.deadline.is_(None), Task.deadline).limit(1000)).all()
        cols = {c: [] for c in BOARD_COLUMNS}
        for t in rows:
            cols.setdefault(t.status, []).append(ser.task(t))
        return {"columns": [{"status": c, "tasks": cols[c]} for c in BOARD_COLUMNS], "total": len(rows)}
    return paginate(db, query.order_by(Task.deadline.is_(None), Task.deadline), params, ser.task)


@router.get("/tasks/{task_id}")
def get_task(task_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    t = p.ensure_task_visible(db, db.get(Task, task_id))
    comments = db.scalars(select(TaskComment).where(TaskComment.task_id == t.id).order_by(TaskComment.created_at)).all()
    subs = db.scalars(select(TaskSubmission).where(TaskSubmission.task_id == t.id).order_by(TaskSubmission.created_at.desc())).all()
    files = db.scalars(select(MediaFile).where(MediaFile.task_id == t.id, MediaFile.status == "uploaded", MediaFile.deleted_at.is_(None))).all()
    extra = db.scalars(select(Profile).join(TaskAssignment, TaskAssignment.profile_id == Profile.id).where(TaskAssignment.task_id == t.id)).all()
    is_assignee = t.assignee_id == p.id or any(x.id == p.id for x in extra)
    return ser.task(t) | {
        "comments": [{"id": str(c.id), "author": ser.ref(c.author), "body": c.body, "created_at": c.created_at.isoformat()} for c in comments],
        "submissions": [ser.submission(s) for s in subs],
        "attachments": [ser.media(m, create_download_url(m.storage_path, m.file_name)) for m in files],
        "assignees": [ser.ref(x) for x in extra],
        "history": list(reversed(t.history or [])),
        "can_edit": p.can_manage(t.branch_id, t.department_id),
        "can_submit": is_assignee and t.status != "approved",
    }


@router.post("/tasks", status_code=201)
def create_task(body: TaskIn, request: Request, p: Principal = Depends(MANAGERS), db: Session = Depends(get_db)):
    branch_id, dept_id = body.branch_id, body.department_id
    project = None
    if body.project_id:
        project = _project(db, p, body.project_id)
        branch_id = branch_id or project.branch_id
        dept_id = dept_id or project.department_id
        if branch_id != project.branch_id:
            raise HTTPException(422, "Task branch must match the project branch")
    if not branch_id:
        raise HTTPException(422, "branch_id or project_id is required")
    p.ensure_manage(branch_id, dept_id)
    tz = org_tz(db, p.org_id)
    assignees = [a for a in [body.assignee_id, *body.extra_assignee_ids] if a]
    for a in assignees:
        get_or_404(db, Profile, a, p.org_id, "Assignee")
    t = Task(organization_id=p.org_id, title=body.title, description=body.description, project_id=body.project_id, branch_id=branch_id,
             department_id=dept_id, assignee_id=body.assignee_id, manager_id=body.manager_id or p.id, created_by=p.id,
             priority=body.priority, start_date=body.start_date, deadline=ensure_aware(body.deadline, tz), weight=body.weight)
    add_task_history(t, p.profile.full_name, "created")
    db.add(t)
    db.flush()
    for a in set(assignees):
        db.add(TaskAssignment(organization_id=p.org_id, task_id=t.id, profile_id=a, assigned_by=p.id))
        if project and not db.scalar(select(ProjectMember.id).where(ProjectMember.project_id == project.id, ProjectMember.profile_id == a)):
            db.add(ProjectMember(organization_id=p.org_id, project_id=project.id, profile_id=a))
    if project:
        recompute_project_progress(db, project.id)
    audit(db, p.org_id, p.id, "task.created", "task", t.id, branch_id=branch_id, summary=t.title, ip=client_ip(request))
    notify(db, org_id=p.org_id, event_type="task_assigned", recipients=assignees, title=f"New task: {t.title}",
           body=(f"Due {t.deadline.astimezone(tz):%d %b %H:%M}. " if t.deadline else "") + f"Assigned by {p.profile.full_name}.",
           idem=f"task-assigned:{t.id}", link=f"/tasks/{t.id}", entity_type="task", entity_id=t.id, branch_id=branch_id)
    db.commit()
    db.refresh(t)
    return ser.task(t)


EMPLOYEE_STATUS_MOVES = {"not_started": {"in_progress"}, "in_progress": {"not_started"}, "rejected": {"in_progress"}, "overdue": {"in_progress"}}


@router.patch("/tasks/{task_id}")
def update_task(task_id: uuid.UUID, body: TaskPatch, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    t = p.ensure_task_visible(db, db.get(Task, task_id))
    data = body.model_dump(exclude_unset=True)
    manager = p.can_manage(t.branch_id, t.department_id)
    if not manager:
        allowed = {"status", "completion_pct"}
        if t.assignee_id != p.id or set(data) - allowed:
            raise HTTPException(403, "Employees can only move their own task between Not Started and In Progress")
        if "status" in data and data["status"] not in EMPLOYEE_STATUS_MOVES.get(t.status, set()):
            raise HTTPException(422, f"Cannot move from {t.status} to {data['status']}; submit an update for review instead")
    elif data.get("status") in ("submitted", "under_review"):
        raise HTTPException(422, "Submitted/Under review states are set by the submission workflow")
    tz = org_tz(db, p.org_id)
    if "deadline" in data:
        data["deadline"] = ensure_aware(data["deadline"], tz)
        t.reminder_sent_at = None
    before = snapshot(t, list(data))
    old_status = t.status
    for k, v in data.items():
        setattr(t, k, v)
    if data.get("status") == "approved":
        t.approved_pct = t.completion_pct = 100
    if "assignee_id" in data and data["assignee_id"]:
        get_or_404(db, Profile, data["assignee_id"], p.org_id, "Assignee")
        if not db.scalar(select(TaskAssignment.id).where(TaskAssignment.task_id == t.id, TaskAssignment.profile_id == data["assignee_id"])):
            db.add(TaskAssignment(organization_id=p.org_id, task_id=t.id, profile_id=data["assignee_id"], assigned_by=p.id))
        notify(db, org_id=p.org_id, event_type="task_assigned", recipients=[data["assignee_id"]], title=f"Task assigned: {t.title}",
               body=f"Assigned by {p.profile.full_name}.", idem=f"task-assigned:{t.id}:{data['assignee_id']}", link=f"/tasks/{t.id}",
               entity_type="task", entity_id=t.id, branch_id=t.branch_id)
    detail = ", ".join(f"{k}: {before.get(k)} -> {v}" for k, v in data.items() if k != "description")
    add_task_history(t, p.profile.full_name, "updated", detail[:300])
    if t.project_id:
        recompute_project_progress(db, t.project_id)
    if old_status != "approved" and t.status == "approved":
        notify(db, org_id=p.org_id, event_type="task_completed", recipients=[t.assignee_id, *[o.id for o in owners(db, p.org_id)]],
               title=f"Task completed: {t.title}", body=f"Marked approved by {p.profile.full_name}.", idem=f"task-completed:{t.id}",
               link=f"/tasks/{t.id}", severity="success", entity_type="task", entity_id=t.id, branch_id=t.branch_id)
    audit(db, p.org_id, p.id, "task.updated", "task", t.id, branch_id=t.branch_id, before=before, after=data)
    db.commit()
    db.refresh(t)
    return ser.task(t)


@router.delete("/tasks/{task_id}")
def delete_task(task_id: uuid.UUID, p: Principal = Depends(MANAGERS), db: Session = Depends(get_db)):
    t = p.ensure_task_visible(db, db.get(Task, task_id))
    p.ensure_manage(t.branch_id, t.department_id)
    t.deleted_at = utcnow()
    if t.project_id:
        recompute_project_progress(db, t.project_id)
    audit(db, p.org_id, p.id, "task.deleted", "task", t.id, branch_id=t.branch_id, summary=t.title)
    db.commit()
    return {"ok": True}


@router.post("/tasks/{task_id}/comments", status_code=201)
def add_comment(task_id: uuid.UUID, body: CommentIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    t = p.ensure_task_visible(db, db.get(Task, task_id))
    c = TaskComment(organization_id=p.org_id, task_id=t.id, author_id=p.id, body=body.body)
    db.add(c)
    add_task_history(t, p.profile.full_name, "commented")
    others = {t.assignee_id, t.manager_id} - {p.id}
    notify(db, org_id=p.org_id, event_type="task_assigned", recipients=others, title=f"New comment on {t.title}",
           body=f"{p.profile.full_name}: {body.body[:140]}", idem=f"comment:{uuid.uuid4()}", link=f"/tasks/{t.id}",
           entity_type="task", entity_id=t.id, branch_id=t.branch_id)
    db.commit()
    return {"id": str(c.id), "author": ser.ref(p.profile), "body": c.body, "created_at": c.created_at.isoformat()}


# ================================================================ submissions
def _reviewers(db: Session, t: Task) -> list:
    ids = [t.manager_id]
    if t.department_id:
        d = db.get(Department, t.department_id)
        if d and d.head_id:
            ids.append(d.head_id)
    return [i for i in ids if i]


@router.get("/submissions")
def list_submissions(status: str | None = None, mine: bool = False, task_id: uuid.UUID | None = None, work_date: date | None = None,
                     params: PageParams = Depends(), p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = select(TaskSubmission).where(*p.submissions_clause())
    if status == "pending":
        q = q.where(TaskSubmission.status.in_(["submitted", "under_review"]))
    elif status:
        q = q.where(TaskSubmission.status == status)
    if mine:
        q = q.where(TaskSubmission.submitted_by == p.id)
    if task_id:
        q = q.where(TaskSubmission.task_id == task_id)
    if work_date:
        q = q.where(TaskSubmission.work_date == work_date)
    return paginate(db, q.order_by(TaskSubmission.created_at.desc()), params,
                    lambda s: ser.submission(s) | {"can_review": p.can_review(s) and s.status in ("submitted", "under_review")})


@router.get("/submissions/{submission_id}")
def get_submission(submission_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    s = db.scalar(select(TaskSubmission).where(TaskSubmission.id == submission_id, *p.submissions_clause()))
    if not s:
        raise HTTPException(404, "Submission not found")
    out = ser.submission(s)
    out["media"] = [ser.media(m, create_download_url(m.storage_path, m.file_name)) for m in s.media if m.status == "uploaded" and m.deleted_at is None]
    return out | {"can_review": p.can_review(s) and s.status in ("submitted", "under_review")}


@router.post("/submissions", status_code=201)
def create_submission(body: SubmissionIn, request: Request, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    t = p.ensure_task_visible(db, db.get(Task, body.task_id))
    is_assignee = t.assignee_id == p.id or db.scalar(select(TaskAssignment.id).where(TaskAssignment.task_id == t.id, TaskAssignment.profile_id == p.id))
    if not is_assignee:
        raise HTTPException(403, "Only an assignee can submit work for this task")
    if t.status == "approved":
        raise HTTPException(409, "Task is already approved")
    if db.scalar(select(TaskSubmission.id).where(TaskSubmission.task_id == t.id, TaskSubmission.submitted_by == p.id,
                                                TaskSubmission.status.in_(["submitted", "under_review"]))):
        raise HTTPException(409, "You already have a submission awaiting review for this task")
    tz = org_tz(db, p.org_id)
    s = TaskSubmission(organization_id=p.org_id, task_id=t.id, project_id=t.project_id, branch_id=t.branch_id, department_id=t.department_id,
                       submitted_by=p.id, work_date=body.work_date or local_now(tz).date(), work_done=body.work_done,
                       completion_pct=body.completion_pct, pending_activities=body.pending_activities, blockers=body.blockers)
    db.add(s)
    t.status = "submitted"
    t.completion_pct = body.completion_pct
    add_task_history(t, p.profile.full_name, "submitted", f"{body.completion_pct}% - {body.work_done[:120]}")
    db.flush()
    audit(db, p.org_id, p.id, "submission.created", "task_submission", s.id, branch_id=t.branch_id,
          summary=f"{t.title}: {body.completion_pct}%", ip=client_ip(request))
    notify(db, org_id=p.org_id, event_type="submission_created", recipients=_reviewers(db, t),
           title=f"Review needed: {t.title}", body=f"{p.profile.full_name} reported {body.completion_pct}% progress."
           + (f" Blocker: {body.blockers[:120]}" if body.blockers else ""),
           idem=f"submission:{s.id}", link=f"/submissions?id={s.id}", entity_type="task_submission", entity_id=s.id, branch_id=t.branch_id)
    db.commit()
    db.refresh(s)
    return ser.submission(s)


@router.post("/submissions/{submission_id}/start-review")
def start_review(submission_id: uuid.UUID, p: Principal = Depends(MANAGERS), db: Session = Depends(get_db)):
    s = db.scalar(select(TaskSubmission).where(TaskSubmission.id == submission_id, *p.submissions_clause()))
    if not s or not p.can_review(s):
        raise HTTPException(404, "Submission not found")
    if s.status == "submitted":
        s.status = "under_review"
        s.reviewer_id = p.id
        if s.task.status == "submitted":
            s.task.status = "under_review"
            add_task_history(s.task, p.profile.full_name, "review_started")
        db.commit()
    return ser.submission(s)


@router.post("/submissions/{submission_id}/review")
def review_submission(submission_id: uuid.UUID, body: ReviewIn, request: Request, p: Principal = Depends(MANAGERS),
                      db: Session = Depends(get_db)):
    s = db.scalar(select(TaskSubmission).where(TaskSubmission.id == submission_id, *p.submissions_clause()))
    if not s:
        raise HTTPException(404, "Submission not found")
    if not p.can_review(s):
        raise HTTPException(403, "You cannot review this submission")
    if s.status not in ("submitted", "under_review"):
        raise HTTPException(409, f"Submission already {s.status}")
    t = s.task
    s.reviewer_id, s.review_note, s.reviewed_at = p.id, body.note, utcnow()
    submitter = s.submitter
    has_video = any(m.kind == "video" and m.status == "uploaded" for m in s.media)
    if body.decision == "approve":
        s.status = "approved"
        t.approved_pct = max(t.approved_pct, s.completion_pct)
        t.completion_pct = max(t.completion_pct, s.completion_pct)
        t.status = "approved" if t.approved_pct >= 100 else "in_progress"
        add_task_history(t, p.profile.full_name, "approved", f"{s.completion_pct}% approved")
        progress = recompute_project_progress(db, t.project_id) if t.project_id else None
        notify(db, org_id=p.org_id, event_type="submission_approved", recipients=[submitter.id], title=f"Approved: {t.title}",
               body=f"{p.profile.full_name} approved your {s.completion_pct}% update." + (f" Note: {body.note}" if body.note else ""),
               idem=f"review:{s.id}", link=f"/tasks/{t.id}", severity="success", entity_type="task_submission", entity_id=s.id,
               branch_id=t.branch_id)
        branch_name = t.branch.name if t.branch else ""
        dept = t.department.name if t.department else ""
        wa = (f"*Submission approved*\n{branch_name} - {dept}\nEmployee: {submitter.full_name}\nTask: {t.title}\n"
              f"Progress: {s.completion_pct}%\nVideo Submitted: {'Yes' if has_video else 'No'}\n"
              f"Pending Work: {s.pending_activities or '-'}\nApproved by: {p.profile.full_name}"
              + (f"\nProject progress: {progress}%" if progress is not None else ""))
        notify(db, org_id=p.org_id, event_type="submission_approved", recipients=[o.id for o in owners(db, p.org_id) if o.id != p.id],
               title=f"{branch_name}: {submitter.full_name} - {t.title} at {s.completion_pct}%",
               body=f"Approved by {p.profile.full_name}. Video: {'yes' if has_video else 'no'}."
               + (f" Project now {progress}%." if progress is not None else ""),
               idem=f"review-owner:{s.id}", link=f"/tasks/{t.id}", severity="success", entity_type="task_submission", entity_id=s.id,
               branch_id=t.branch_id, whatsapp_text=wa)
        if t.status == "approved":
            notify(db, org_id=p.org_id, event_type="task_completed", recipients=[t.manager_id], title=f"Task completed: {t.title}",
                   body=f"{submitter.full_name}'s work reached 100% and was approved.", idem=f"task-completed:{t.id}",
                   link=f"/tasks/{t.id}", severity="success", entity_type="task", entity_id=t.id, branch_id=t.branch_id)
    else:
        s.status = "rejected"
        t.status = "rejected"
        t.completion_pct = t.approved_pct
        add_task_history(t, p.profile.full_name, "rejected", body.note)
        notify(db, org_id=p.org_id, event_type="submission_rejected", recipients=[submitter.id], title=f"Changes requested: {t.title}",
               body=f"{p.profile.full_name}: {body.note}", idem=f"review:{s.id}", link=f"/tasks/{t.id}", severity="warning",
               entity_type="task_submission", entity_id=s.id, branch_id=t.branch_id)
    audit(db, p.org_id, p.id, f"submission.{s.status}", "task_submission", s.id, branch_id=t.branch_id,
          summary=f"{t.title}: {s.completion_pct}% {s.status}", after={"note": body.note}, ip=client_ip(request))
    db.commit()
    db.refresh(s)
    return ser.submission(s) | {"task_status": t.status, "task_approved_pct": t.approved_pct,
                                "project_progress": t.project.progress if t.project else None}


# ================================================================ employee workspace
@router.get("/workspace")
def workspace(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    from datetime import timedelta

    from app.services.analytics import OPEN
    tz = org_tz(db, p.org_id)
    today = local_now(tz).date()
    now = utcnow()
    assigned = select(TaskAssignment.task_id).where(TaskAssignment.profile_id == p.id)
    mine = db.scalars(select(Task).where(Task.organization_id == p.org_id, Task.deleted_at.is_(None),
                                         or_(Task.assignee_id == p.id, Task.id.in_(assigned))).order_by(Task.deadline)).all()
    projects = db.scalars(select(Project).join(ProjectMember, ProjectMember.project_id == Project.id)
                          .where(ProjectMember.profile_id == p.id, Project.deleted_at.is_(None))).all()
    subs = db.scalars(select(TaskSubmission).where(TaskSubmission.submitted_by == p.id).order_by(TaskSubmission.created_at.desc()).limit(20)).all()
    from app.models import Event, EventAssignment
    from app.services.timeutil import local_day_bounds
    d0, d1 = local_day_bounds(tz, today)
    events = db.scalars(select(Event).join(EventAssignment, EventAssignment.event_id == Event.id)
                        .where(EventAssignment.profile_id == p.id, Event.deleted_at.is_(None), Event.start_at >= d0,
                               Event.start_at < d1 + timedelta(days=7)).order_by(Event.start_at)).all()
    open_tasks = [t for t in mine if t.status in OPEN]
    return {
        "today": today.isoformat(),
        "my_tasks": [ser.task(t) for t in open_tasks],
        "todays_work": [ser.task(t) for t in open_tasks if (t.deadline and t.deadline < d1) or t.status in ("in_progress", "overdue")],
        "upcoming_deadlines": [ser.task(t) for t in open_tasks if t.deadline and now <= t.deadline <= now + timedelta(days=7)],
        "completed": [ser.task(t) for t in mine if t.status == "approved"][:20],
        "pending_approvals": [ser.submission(s) for s in subs if s.status in ("submitted", "under_review")],
        "recent_submissions": [ser.submission(s) for s in subs],
        "projects": [ser.project(x) for x in projects],
        "events": [ser.event(e) for e in events],
        "submitted_today": any(s.work_date == today for s in subs),
    }
