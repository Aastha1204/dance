"""Response serializers (ORM -> JSON-safe dicts)."""
from decimal import Decimal


def _f(v):
    return float(v) if isinstance(v, Decimal) else v


def _iso(v):
    return v.isoformat() if v is not None else None


def ref(p):
    return {"id": str(p.id), "name": getattr(p, "full_name", None) or getattr(p, "name", None)} if p else None


def profile(p, brief=False):
    d = {"id": str(p.id), "full_name": p.full_name, "email": p.email, "role": p.role, "job_title": p.job_title,
         "phone": p.phone, "is_active": p.is_active}
    if brief:
        return d
    return d | {"primary_branch_id": str(p.primary_branch_id) if p.primary_branch_id else None,
                "department_id": str(p.department_id) if p.department_id else None, "whatsapp_opt_in": p.whatsapp_opt_in,
                "skills": p.skills or [], "last_login_at": _iso(p.last_login_at), "created_at": _iso(p.created_at),
                "branch_roles": [{"branch_id": str(r.branch_id), "role": r.role,
                                  "department_id": str(r.department_id) if r.department_id else None} for r in p.branch_roles]}


def branch(b):
    return {"id": str(b.id), "name": b.name, "code": b.code, "city": b.city, "address": b.address, "phone": b.phone,
            "email": b.email, "status": b.status, "manager": ref(b.manager), "created_at": _iso(b.created_at)}


def department(d):
    return {"id": str(d.id), "branch_id": str(d.branch_id), "name": d.name, "category": d.category,
            "description": d.description, "head": ref(d.head)}


def client(c):
    return {"id": str(c.id), "name": c.name, "company": c.company, "phone": c.phone, "email": c.email}


def project(x):
    return {"id": str(x.id), "title": x.title, "category": x.category, "description": x.description, "status": x.status,
            "progress": x.progress, "branch": ref(x.branch), "department": ref(x.department), "client": client(x.client) if x.client else None,
            "manager": ref(x.manager), "start_date": _iso(x.start_date), "end_date": _iso(x.end_date), "deadline": _iso(x.deadline),
            "budget": _f(x.budget), "created_at": _iso(x.created_at), "updated_at": _iso(x.updated_at)}


def task(t):
    return {"id": str(t.id), "title": t.title, "description": t.description, "status": t.status, "priority": t.priority,
            "project": {"id": str(t.project.id), "title": t.project.title} if t.project else None,
            "branch": ref(t.branch), "department": ref(t.department), "assignee": ref(t.assignee), "manager": ref(t.manager),
            "start_date": _iso(t.start_date), "deadline": _iso(t.deadline), "completion_pct": t.completion_pct,
            "approved_pct": t.approved_pct, "weight": t.weight, "created_at": _iso(t.created_at), "updated_at": _iso(t.updated_at)}


def media(m, url: str | None = None):
    return {"id": str(m.id), "file_name": m.file_name, "mime_type": m.mime_type, "size_bytes": m.size_bytes, "kind": m.kind,
            "status": m.status, "uploaded_at": _iso(m.uploaded_at), "uploaded_by": str(m.uploaded_by) if m.uploaded_by else None,
            "task_id": str(m.task_id) if m.task_id else None, "submission_id": str(m.submission_id) if m.submission_id else None,
            "project_id": str(m.project_id) if m.project_id else None, "event_id": str(m.event_id) if m.event_id else None,
            "url": url}


def submission(s):
    return {"id": str(s.id), "task": {"id": str(s.task.id), "title": s.task.title, "approved_pct": s.task.approved_pct} if s.task else None,
            "project_id": str(s.project_id) if s.project_id else None, "submitted_by": ref(s.submitter), "work_date": _iso(s.work_date),
            "work_done": s.work_done, "completion_pct": s.completion_pct, "pending_activities": s.pending_activities,
            "blockers": s.blockers, "status": s.status, "reviewer": ref(s.reviewer), "review_note": s.review_note,
            "reviewed_at": _iso(s.reviewed_at), "created_at": _iso(s.created_at),
            "media": [media(m) for m in s.media if m.deleted_at is None]}


def event(e):
    return {"id": str(e.id), "code": e.code, "title": e.title, "category": e.category, "client_name": e.client_name,
            "branch": ref(e.branch), "department": ref(e.department), "studio": ref(e.studio),
            "project_id": str(e.project_id) if e.project_id else None, "description": e.description, "venue": e.venue,
            "start_at": _iso(e.start_at), "end_at": _iso(e.end_at), "deadline": _iso(e.deadline), "priority": e.priority,
            "budget": _f(e.budget), "status": e.status, "recurrence": e.recurrence,
            "parent_event_id": str(e.parent_event_id) if e.parent_event_id else None,
            "assignees": [{"id": str(a.profile_id), "name": a.profile.full_name if a.profile else None, "role": a.role} for a in e.assignments],
            "milestones": [{"id": str(m.id), "title": m.title, "due_at": _iso(m.due_at), "status": m.status} for m in e.milestones],
            "created_at": _iso(e.created_at)}


def studio(s):
    return {"id": str(s.id), "branch": ref(s.branch), "name": s.name, "capacity": s.capacity, "area_sqft": s.area_sqft,
            "hourly_rate": _f(s.hourly_rate), "status": s.status, "equipment": s.equipment or [], "maintenance_log": s.maintenance_log or []}


def booking(b):
    return {"id": str(b.id), "studio": ref(b.studio), "title": b.title, "booking_type": b.booking_type, "start_at": _iso(b.start_at),
            "end_at": _iso(b.end_at), "status": b.status, "event_id": str(b.event_id) if b.event_id else None, "notes": b.notes}


def batch(b, enrolled: int | None = None):
    return {"id": str(b.id), "branch": ref(b.branch), "name": b.name, "dance_style": b.dance_style, "level": b.level,
            "instructor": ref(b.instructor), "studio": ref(b.studio), "class_days": b.class_days, "start_time": b.start_time.strftime("%H:%M"),
            "end_time": b.end_time.strftime("%H:%M"), "capacity": b.capacity, "grace_minutes": b.grace_minutes, "is_active": b.is_active,
            "enrolled": enrolled}


def student(s, with_qr=False):
    d = {"id": str(s.id), "full_name": s.full_name, "phone": s.phone, "email": s.email, "date_of_birth": _iso(s.date_of_birth),
         "parent_name": s.parent_name, "parent_phone": s.parent_phone, "branch": ref(s.branch), "status": s.status,
         "joined_on": _iso(s.joined_on), "notes": s.notes,
         "batches": [{"id": str(e.batch.id), "name": e.batch.name, "status": e.status} for e in s.enrollments if e.batch]}
    if with_qr:
        d["qr_token"] = s.qr_token
    return d


def membership(m):
    return {"id": str(m.id), "plan_name": m.plan_name, "start_date": _iso(m.start_date), "end_date": _iso(m.end_date),
            "fee_amount": _f(m.fee_amount), "status": m.status}


def payment(x):
    return {"id": str(x.id), "amount": _f(x.amount), "direction": x.direction, "category": x.category, "paid_on": _iso(x.paid_on),
            "due_on": _iso(x.due_on), "method": x.method, "status": x.status, "reference": x.reference,
            "student_id": str(x.student_id) if x.student_id else None}


def attendance(r):
    return {"id": str(r.id), "student": ref(r.student), "batch": ref(r.batch), "session_date": _iso(r.session_date), "status": r.status,
            "source": r.source, "check_in_at": _iso(r.check_in_at), "recorded_by": str(r.recorded_by) if r.recorded_by else None}


def notification(n):
    return {"id": str(n.id), "type": n.type, "title": n.title, "body": n.body, "link": n.link, "severity": n.severity,
            "is_read": n.is_read, "created_at": _iso(n.created_at), "entity_type": n.entity_type,
            "entity_id": str(n.entity_id) if n.entity_id else None}


def delivery(l):
    return {"id": str(l.id), "channel": l.channel, "direction": l.direction, "to": l.to_address, "template": l.template,
            "message": l.message, "status": l.status, "provider": l.provider, "provider_message_id": l.provider_message_id,
            "attempts": l.attempts, "last_error": l.last_error, "sent_at": _iso(l.sent_at), "created_at": _iso(l.created_at),
            "simulated": l.status == "simulated" or l.provider in ("simulator", "email_simulator")}
