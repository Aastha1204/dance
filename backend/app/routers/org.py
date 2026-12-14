"""Branches, departments, employees, clients, organisation settings, audit log."""
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.deps import get_principal, require_roles
from app.core.permissions import Principal
from app.core.security import hash_password
from app.models import (
    AuditLog,
    Branch,
    Client,
    Department,
    Event,
    Organization,
    Profile,
    Project,
    Role,
    Student,
    StudentBatch,
    Studio,
    UserBranchRole,
)
from app.routers._common import PageParams, client_ip, get_or_404, paginate
from app.schemas import ser
from app.schemas.inputs import BranchIn, BranchPatch, ClientIn, DepartmentIn, DepartmentPatch, EmployeeIn, EmployeePatch, OrgPatch
from app.services import analytics
from app.services.audit import audit, snapshot

router = APIRouter(prefix="/api", tags=["organisation"])
OWNER = require_roles(Role.OWNER)


# ---------------------------------------------------------------- branches
@router.get("/branches")
def list_branches(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.scalars(select(Branch).where(Branch.organization_id == p.org_id, Branch.deleted_at.is_(None),
                                           Branch.id.in_(p.branch_ids)).order_by(Branch.name)).all()
    perf = {b["branch_id"]: b for b in analytics.branch_performance(db, Principal(**{**p.__dict__, "selected_branch_id": None}))}
    return [ser.branch(b) | {"stats": perf.get(str(b.id))} for b in rows]


@router.get("/branches/{branch_id}")
def get_branch(branch_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    b = get_or_404(db, Branch, branch_id, p.org_id, "Branch")
    p.ensure_branch(b.id)
    scoped = Principal(**{**p.__dict__, "selected_branch_id": b.id})
    depts = db.scalars(select(Department).where(Department.branch_id == b.id, Department.deleted_at.is_(None)).order_by(Department.name)).all()
    staff = db.scalars(select(Profile).where(*scoped.profiles_clause()).order_by(Profile.full_name)).all()
    studios = db.scalars(select(Studio).where(Studio.branch_id == b.id, Studio.deleted_at.is_(None))).all()
    projects = analytics.project_progress(db, scoped)
    upcoming = db.scalars(select(Event).where(*scoped.events_clause(), Event.start_at >= utcnow()).order_by(Event.start_at).limit(15)).all()
    batches = db.scalars(select(StudentBatch).where(*scoped.batches_clause())).all()
    students = db.scalar(select(func.count()).select_from(Student).where(*scoped.students_clause(), Student.status == "active")) or 0
    perf = analytics.branch_performance(db, scoped)
    today = utcnow().date()
    return {
        "branch": ser.branch(b),
        "stats": perf[0] if perf else None,
        "departments": [ser.department(d) for d in depts],
        "employees": [ser.profile(s, brief=True) for s in staff],
        "studios": [ser.studio(s) for s in studios],
        "projects": projects,
        "upcoming_events": [ser.event(e) for e in upcoming],
        "batches": [ser.batch(x) for x in batches],
        "active_students": students,
        "attendance_30d": analytics.attendance_summary(db, scoped, today - timedelta(days=30), today) if scoped.role != Role.EMPLOYEE else None,
    }


@router.post("/branches", status_code=201)
def create_branch(body: BranchIn, request: Request, p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    if db.scalar(select(Branch.id).where(Branch.organization_id == p.org_id, Branch.code == body.code.upper())):
        raise HTTPException(409, "Branch code already exists")
    b = Branch(organization_id=p.org_id, **body.model_dump() | {"code": body.code.upper()})
    db.add(b)
    db.flush()
    audit(db, p.org_id, p.id, "branch.created", "branch", b.id, branch_id=b.id, summary=b.name, ip=client_ip(request))
    db.commit()
    return ser.branch(b)


@router.patch("/branches/{branch_id}")
def update_branch(branch_id: uuid.UUID, body: BranchPatch, p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    b = get_or_404(db, Branch, branch_id, p.org_id, "Branch")
    before = snapshot(b, list(body.model_fields_set))
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(b, k, v)
    if body.manager_id:
        mgr = get_or_404(db, Profile, body.manager_id, p.org_id, "Manager")
        if not db.scalar(select(UserBranchRole.id).where(UserBranchRole.profile_id == mgr.id, UserBranchRole.branch_id == b.id,
                                                         UserBranchRole.role == Role.BRANCH_MANAGER)):
            db.add(UserBranchRole(organization_id=p.org_id, profile_id=mgr.id, branch_id=b.id, role=Role.BRANCH_MANAGER))
    audit(db, p.org_id, p.id, "branch.updated", "branch", b.id, branch_id=b.id, before=before, after=body.model_dump(exclude_unset=True))
    db.commit()
    return ser.branch(b)


@router.delete("/branches/{branch_id}")
def delete_branch(branch_id: uuid.UUID, p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    b = get_or_404(db, Branch, branch_id, p.org_id, "Branch")
    open_projects = db.scalar(select(func.count()).select_from(Project).where(Project.branch_id == b.id, Project.deleted_at.is_(None),
                                                                              Project.status.in_(["planning", "active"])))
    if open_projects:
        raise HTTPException(409, f"Branch has {open_projects} open projects; close or move them first")
    b.deleted_at = utcnow()
    b.status = "inactive"
    audit(db, p.org_id, p.id, "branch.deleted", "branch", b.id, branch_id=b.id, summary=b.name)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- departments
@router.get("/departments")
def list_departments(branch_id: uuid.UUID | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = select(Department).where(Department.organization_id == p.org_id, Department.deleted_at.is_(None), p.branch_clause(Department.branch_id))
    if branch_id:
        q = q.where(Department.branch_id == branch_id)
    if p.role == Role.DEPARTMENT_HEAD:
        q = q.where(Department.id.in_(p.department_ids or {uuid.uuid4()}))
    rows = db.scalars(q.order_by(Department.name)).all()
    perf = {(d["department"], d["branch"]): d for d in analytics.department_performance(db, p)}
    branches = {b.id: b.name for b in db.scalars(select(Branch).where(Branch.organization_id == p.org_id))}
    staff = dict(db.execute(select(Profile.department_id, func.count()).where(Profile.organization_id == p.org_id,
                                                                            Profile.deleted_at.is_(None)).group_by(Profile.department_id)).all())
    active = dict(db.execute(select(Project.department_id, func.count()).where(Project.organization_id == p.org_id, Project.deleted_at.is_(None),
                                                                             Project.status.in_(["planning", "active"])).group_by(Project.department_id)).all())
    return [ser.department(d) | {"branch_name": branches.get(d.branch_id), "employees": staff.get(d.id, 0), "active_projects": active.get(d.id, 0),
                                 "stats": perf.get((d.name, branches.get(d.branch_id)))} for d in rows]


@router.post("/departments", status_code=201)
def create_department(body: DepartmentIn, p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    get_or_404(db, Branch, body.branch_id, p.org_id, "Branch")
    if db.scalar(select(Department.id).where(Department.branch_id == body.branch_id, Department.name == body.name, Department.deleted_at.is_(None))):
        raise HTTPException(409, "Department already exists in this branch")
    d = Department(organization_id=p.org_id, **body.model_dump())
    db.add(d)
    db.flush()
    if body.head_id:
        _assign_head(db, p, d, body.head_id)
    audit(db, p.org_id, p.id, "department.created", "department", d.id, branch_id=d.branch_id, summary=d.name)
    db.commit()
    return ser.department(d)


def _assign_head(db: Session, p: Principal, d: Department, head_id: uuid.UUID) -> None:
    head = get_or_404(db, Profile, head_id, p.org_id, "Department head")
    d.head_id = head.id
    if not db.scalar(select(UserBranchRole.id).where(UserBranchRole.profile_id == head.id, UserBranchRole.department_id == d.id)):
        db.add(UserBranchRole(organization_id=p.org_id, profile_id=head.id, branch_id=d.branch_id, role=Role.DEPARTMENT_HEAD, department_id=d.id))


@router.patch("/departments/{dept_id}")
def update_department(dept_id: uuid.UUID, body: DepartmentPatch, p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    d = get_or_404(db, Department, dept_id, p.org_id, "Department")
    data = body.model_dump(exclude_unset=True)
    head = data.pop("head_id", None)
    for k, v in data.items():
        setattr(d, k, v)
    if head:
        _assign_head(db, p, d, head)
    audit(db, p.org_id, p.id, "department.updated", "department", d.id, branch_id=d.branch_id, after=body.model_dump(exclude_unset=True))
    db.commit()
    return ser.department(d)


@router.delete("/departments/{dept_id}")
def delete_department(dept_id: uuid.UUID, p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    d = get_or_404(db, Department, dept_id, p.org_id, "Department")
    d.deleted_at = utcnow()
    audit(db, p.org_id, p.id, "department.deleted", "department", d.id, branch_id=d.branch_id, summary=d.name)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- employees
@router.get("/employees")
def list_employees(
    branch_id: uuid.UUID | None = None, department_id: uuid.UUID | None = None, role: str | None = None, q: str | None = None,
    params: PageParams = Depends(), p: Principal = Depends(get_principal), db: Session = Depends(get_db),
):
    query = select(Profile).where(*p.profiles_clause())
    if branch_id:
        p.ensure_branch(branch_id)
        in_branch = select(UserBranchRole.profile_id).where(UserBranchRole.branch_id == branch_id)
        query = query.where(or_(Profile.primary_branch_id == branch_id, Profile.id.in_(in_branch)))
    if department_id:
        query = query.where(Profile.department_id == department_id)
    if role:
        query = query.where(Profile.role == role)
    if q:
        query = query.where(or_(Profile.full_name.ilike(f"%{q}%"), Profile.email.ilike(f"%{q}%"), Profile.job_title.ilike(f"%{q}%")))
    branches = {b.id: b.name for b in db.scalars(select(Branch).where(Branch.organization_id == p.org_id))}
    depts = {d.id: d.name for d in db.scalars(select(Department).where(Department.organization_id == p.org_id))}
    return paginate(db, query.order_by(Profile.full_name), params,
                    lambda x: ser.profile(x) | {"branch_name": branches.get(x.primary_branch_id), "department_name": depts.get(x.department_id)})


@router.get("/employees/{profile_id}")
def get_employee(profile_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof = db.scalar(select(Profile).where(Profile.id == profile_id, *p.profiles_clause()))
    if not prof:
        raise HTTPException(404, "Employee not found")
    from app.models import Task
    from app.services.analytics import OPEN, task_brief
    tasks = db.scalars(select(Task).where(Task.assignee_id == prof.id, Task.deleted_at.is_(None)).order_by(Task.deadline).limit(50)).all()
    return {"employee": ser.profile(prof), "tasks": [task_brief(t) for t in tasks],
            "open_tasks": sum(1 for t in tasks if t.status in OPEN), "approved_tasks": sum(1 for t in tasks if t.status == "approved")}


@router.post("/employees", status_code=201)
def create_employee(body: EmployeeIn, request: Request, p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER)),
                    db: Session = Depends(get_db)):
    if body.role == Role.OWNER and not p.is_owner:
        raise HTTPException(403, "Only the owner can create owners")
    if p.role == Role.BRANCH_MANAGER and body.role == Role.BRANCH_MANAGER:
        raise HTTPException(403, "Branch managers cannot create branch managers")
    for bid in [body.primary_branch_id, *body.extra_branch_ids]:
        get_or_404(db, Branch, bid, p.org_id, "Branch")
        p.ensure_branch(bid)
    if db.scalar(select(Profile.id).where(func.lower(Profile.email) == body.email.lower())):
        raise HTTPException(409, "Email already in use")
    if settings.AUTH_PROVIDER == "local" and not body.password:
        raise HTTPException(422, "password is required with local authentication")
    auth_id = str(uuid.uuid4())
    if settings.AUTH_PROVIDER == "supabase":
        auth_id = _supabase_create_user(body.email, body.password)
    prof = Profile(organization_id=p.org_id, auth_user_id=auth_id, email=body.email.lower(), full_name=body.full_name, phone=body.phone,
                   role=body.role, job_title=body.job_title, primary_branch_id=body.primary_branch_id, department_id=body.department_id,
                   whatsapp_opt_in=body.whatsapp_opt_in, skills=body.skills,
                   password_hash=hash_password(body.password) if body.password and settings.AUTH_PROVIDER == "local" else None)
    db.add(prof)
    db.flush()
    for bid in {body.primary_branch_id, *body.extra_branch_ids}:
        db.add(UserBranchRole(organization_id=p.org_id, profile_id=prof.id, branch_id=bid, role=body.role,
                              department_id=body.department_id if body.role == Role.DEPARTMENT_HEAD else None))
    if body.role == Role.DEPARTMENT_HEAD and body.department_id:
        dept = get_or_404(db, Department, body.department_id, p.org_id, "Department")
        dept.head_id = prof.id
    audit(db, p.org_id, p.id, "employee.created", "profile", prof.id, branch_id=body.primary_branch_id,
          summary=f"{prof.full_name} ({prof.role})", ip=client_ip(request))
    db.commit()
    db.refresh(prof)
    return ser.profile(prof)


def _supabase_create_user(email: str, password: str | None) -> str:
    import httpx
    if not (settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY):
        raise HTTPException(500, "Supabase admin API not configured")
    r = httpx.post(f"{settings.SUPABASE_URL}/auth/v1/admin/users",
                   headers={"apikey": settings.SUPABASE_SERVICE_ROLE_KEY, "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}"},
                   json={"email": email, "password": password, "email_confirm": True}, timeout=15)
    if r.status_code >= 400:
        raise HTTPException(400, f"Supabase user creation failed: {r.text[:200]}")
    return r.json()["id"]


@router.patch("/employees/{profile_id}")
def update_employee(profile_id: uuid.UUID, body: EmployeePatch, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    prof = db.scalar(select(Profile).where(Profile.id == profile_id, *p.profiles_clause()))
    if not prof:
        raise HTTPException(404, "Employee not found")
    is_self = prof.id == p.id
    data = body.model_dump(exclude_unset=True)
    if not (p.is_owner or (p.role == Role.BRANCH_MANAGER and prof.role != Role.OWNER)):
        if not is_self or set(data) - {"phone", "whatsapp_opt_in", "skills"}:
            raise HTTPException(403, "You can only update your own phone, WhatsApp opt-in and skills")
    if is_self and data.get("is_active") is False:
        raise HTTPException(400, "You cannot deactivate yourself")
    before = snapshot(prof, list(data))
    for k, v in data.items():
        setattr(prof, k, v)
    audit(db, p.org_id, p.id, "employee.updated", "profile", prof.id, branch_id=prof.primary_branch_id, before=before, after=data)
    db.commit()
    return ser.profile(prof)


# ---------------------------------------------------------------- clients
@router.get("/clients")
def list_clients(q: str | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    query = select(Client).where(Client.organization_id == p.org_id, Client.deleted_at.is_(None))
    if q:
        query = query.where(Client.name.ilike(f"%{q}%"))
    return [ser.client(c) for c in db.scalars(query.order_by(Client.name).limit(200))]


@router.post("/clients", status_code=201)
def create_client(body: ClientIn, p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER, Role.DEPARTMENT_HEAD)),
                  db: Session = Depends(get_db)):
    c = Client(organization_id=p.org_id, **body.model_dump())
    db.add(c)
    db.commit()
    return ser.client(c)


# ---------------------------------------------------------------- org settings / audit
@router.get("/settings/organization")
def get_org(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    o = db.get(Organization, p.org_id)
    return {"id": str(o.id), "name": o.name, "slug": o.slug, "timezone": o.timezone, "is_demo": o.is_demo}


@router.patch("/settings/organization")
def update_org(body: OrgPatch, p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    o = db.get(Organization, p.org_id)
    if body.timezone:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(body.timezone)
        except ZoneInfoNotFoundError:
            raise HTTPException(422, "Unknown timezone")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(o, k, v)
    audit(db, p.org_id, p.id, "organization.updated", "organization", o.id, after=body.model_dump(exclude_unset=True))
    db.commit()
    return {"ok": True}


@router.get("/audit-logs")
def audit_logs(entity_type: str | None = None, entity_id: uuid.UUID | None = None, params: PageParams = Depends(),
               p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER)), db: Session = Depends(get_db)):
    q = select(AuditLog).where(AuditLog.organization_id == p.org_id)
    if not p.is_owner:
        q = q.where(AuditLog.branch_id.in_(p.branch_ids))
    if entity_type:
        q = q.where(AuditLog.entity_type == entity_type)
    if entity_id:
        q = q.where(AuditLog.entity_id == entity_id)
    return paginate(db, q.order_by(AuditLog.created_at.desc()), params,
                    lambda r: {"id": str(r.id), "at": r.created_at.isoformat(), "actor_id": str(r.actor_id) if r.actor_id else None,
                               "action": r.action, "entity_type": r.entity_type, "entity_id": str(r.entity_id) if r.entity_id else None,
                               "summary": r.summary, "before": r.before, "after": r.after, "ip": r.ip})


@router.get("/lookups")
def lookups(p: Principal = Depends(get_principal), db: Session = Depends(get_db),
            branch_id: uuid.UUID | None = Query(None)):
    """Small reference lists for form dropdowns (scoped)."""
    bq = select(Branch).where(Branch.organization_id == p.org_id, Branch.deleted_at.is_(None), Branch.id.in_(p.branch_ids))
    dq = select(Department).where(Department.organization_id == p.org_id, Department.deleted_at.is_(None), Department.branch_id.in_(p.branch_ids))
    sq = select(Studio).where(Studio.organization_id == p.org_id, Studio.deleted_at.is_(None), Studio.branch_id.in_(p.branch_ids))
    pq = select(Profile).where(Profile.organization_id == p.org_id, Profile.deleted_at.is_(None), Profile.is_active.is_(True))
    if branch_id:
        dq, sq = dq.where(Department.branch_id == branch_id), sq.where(Studio.branch_id == branch_id)
        pq = pq.where(or_(Profile.primary_branch_id == branch_id,
                          Profile.id.in_(select(UserBranchRole.profile_id).where(UserBranchRole.branch_id == branch_id))))
    elif not p.is_owner:
        pq = pq.where(or_(Profile.primary_branch_id.in_(p.branch_ids),
                          Profile.id.in_(select(UserBranchRole.profile_id).where(UserBranchRole.branch_id.in_(p.branch_ids)))))
    projq = select(Project).where(*p.projects_clause(), Project.status.in_(["planning", "active", "on_hold"]))
    return {
        "branches": [{"id": str(b.id), "name": b.name} for b in db.scalars(bq.order_by(Branch.name))],
        "departments": [{"id": str(d.id), "name": d.name, "branch_id": str(d.branch_id), "category": d.category} for d in db.scalars(dq.order_by(Department.name))],
        "studios": [{"id": str(s.id), "name": s.name, "branch_id": str(s.branch_id)} for s in db.scalars(sq.order_by(Studio.name))],
        "people": [{"id": str(x.id), "name": x.full_name, "role": x.role, "job_title": x.job_title,
                    "branch_id": str(x.primary_branch_id) if x.primary_branch_id else None,
                    "department_id": str(x.department_id) if x.department_id else None} for x in db.scalars(pq.order_by(Profile.full_name))],
        "projects": [{"id": str(x.id), "title": x.title, "branch_id": str(x.branch_id),
                      "department_id": str(x.department_id) if x.department_id else None} for x in db.scalars(projq.order_by(Project.title))],
        "clients": [{"id": str(c.id), "name": c.name} for c in db.scalars(select(Client).where(Client.organization_id == p.org_id,
                                                                                               Client.deleted_at.is_(None)).order_by(Client.name))],
    }
