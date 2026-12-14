import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db, utcnow
from app.core.deps import get_principal
from app.core.permissions import Principal
from app.models import Branch, Department, Event, EventAssignment, EventMilestone, Profile, Project, Studio, StudioBooking
from app.routers._common import client_ip, get_or_404
from app.schemas import ser
from app.schemas.inputs import ConflictCheckIn, EventIn, EventPatch, MilestoneIn
from app.services.audit import audit, snapshot
from app.services.event_template import event_whatsapp
from app.services.notifications import notify
from app.services.scheduling import expand_recurrence, find_conflicts, raise_if_conflicts
from app.services.timeutil import ensure_aware, org_tz

router = APIRouter(prefix="/api/events", tags=["events"])


def _next_code(db: Session, org_id) -> str:
    n = db.scalar(select(func.count()).select_from(Event).where(Event.organization_id == org_id)) or 0
    while True:
        n += 1
        code = f"EVT-{n:05d}"
        if not db.scalar(select(Event.id).where(Event.organization_id == org_id, Event.code == code)):
            return code


def _validate_refs(db: Session, p: Principal, branch_id, department_id, studio_id, project_id, assignee_ids):
    get_or_404(db, Branch, branch_id, p.org_id, "Branch")
    if department_id:
        d = get_or_404(db, Department, department_id, p.org_id, "Department")
        if d.branch_id != branch_id:
            raise HTTPException(422, "Department does not belong to the selected branch")
    if studio_id:
        s = get_or_404(db, Studio, studio_id, p.org_id, "Studio")
        if s.branch_id != branch_id:
            raise HTTPException(422, "Studio does not belong to the selected branch")
        if s.status != "available":
            raise HTTPException(409, f"Studio is {s.status}")
    if project_id:
        get_or_404(db, Project, project_id, p.org_id, "Project")
    for aid in assignee_ids:
        get_or_404(db, Profile, aid, p.org_id, "Assignee")


def _sync_booking(db: Session, ev: Event, actor_id) -> None:
    b = db.scalar(select(StudioBooking).where(StudioBooking.event_id == ev.id))
    if ev.studio_id and ev.status != "cancelled":
        if not b:
            b = StudioBooking(organization_id=ev.organization_id, studio_id=ev.studio_id, branch_id=ev.branch_id, event_id=ev.id,
                              booked_by=actor_id, title=ev.title, booking_type="event", start_at=ev.start_at, end_at=ev.end_at)
            db.add(b)
        b.studio_id, b.start_at, b.end_at, b.title, b.status = ev.studio_id, ev.start_at, ev.end_at, ev.title, "confirmed"
    elif b:
        b.status = "cancelled"


@router.get("")
def list_events(
    start: datetime | None = None, end: datetime | None = None, branch_id: uuid.UUID | None = None,
    department_id: uuid.UUID | None = None, category: str | None = None, status: str | None = None,
    assignee_id: uuid.UUID | None = None, q: str | None = None, limit: int = Query(500, le=2000),
    p: Principal = Depends(get_principal), db: Session = Depends(get_db),
):
    tz = org_tz(db, p.org_id)
    query = select(Event).where(*p.events_clause())
    if start:
        query = query.where(Event.end_at >= ensure_aware(start, tz))
    if end:
        query = query.where(Event.start_at <= ensure_aware(end, tz))
    if branch_id:
        query = query.where(Event.branch_id == branch_id)
    if department_id:
        query = query.where(Event.department_id == department_id)
    if category:
        query = query.where(Event.category == category)
    if status:
        query = query.where(Event.status == status)
    if assignee_id:
        query = query.where(Event.id.in_(select(EventAssignment.event_id).where(EventAssignment.profile_id == assignee_id)))
    if q:
        query = query.where(Event.title.ilike(f"%{q}%") | Event.client_name.ilike(f"%{q}%") | Event.code.ilike(f"%{q}%"))
    return [ser.event(e) for e in db.scalars(query.order_by(Event.start_at).limit(limit)).unique()]


@router.get("/{event_id}")
def get_event(event_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    ev = db.scalar(select(Event).where(Event.id == event_id, *p.events_clause()))
    if not ev:
        raise HTTPException(404, "Event not found")
    from app.models import MediaFile
    from app.services.storage import create_download_url
    files = db.scalars(select(MediaFile).where(MediaFile.event_id == ev.id, MediaFile.status == "uploaded", MediaFile.deleted_at.is_(None))).all()
    series = []
    root = ev.parent_event_id or ev.id
    series = db.scalars(select(Event).where(((Event.parent_event_id == root) | (Event.id == root)), Event.deleted_at.is_(None))
                        .order_by(Event.start_at)).all()
    return ser.event(ev) | {"attachments": [ser.media(m, create_download_url(m.storage_path, m.file_name)) for m in files],
                            "series": [{"id": str(s.id), "start_at": s.start_at.isoformat(), "status": s.status} for s in series] if len(series) > 1 else [],
                            "can_edit": p.can_manage(ev.branch_id, ev.department_id)}


@router.post("/check-conflicts")
def check_conflicts(body: ConflictCheckIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    tz = org_tz(db, p.org_id)
    start, end = ensure_aware(body.start_at, tz), ensure_aware(body.end_at, tz)
    windows = expand_recurrence(start, end, body.recurrence.model_dump(mode="json") if body.recurrence else None, tz)
    excl = {body.exclude_event_id} if body.exclude_event_id else set()
    c = find_conflicts(db, p.org_id, windows, body.assignee_ids, body.studio_id, excl)
    return c | {"occurrences": len(windows), "has_conflicts": bool(c["employee"] or c["studio"])}


@router.post("", status_code=201)
def create_event(body: EventIn, request: Request, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    p.ensure_manage(body.branch_id, body.department_id)
    _validate_refs(db, p, body.branch_id, body.department_id, body.studio_id, body.project_id, body.assignee_ids)
    tz = org_tz(db, p.org_id)
    start, end = ensure_aware(body.start_at, tz), ensure_aware(body.end_at, tz)
    rec = body.recurrence.model_dump(mode="json") if body.recurrence else None
    windows = expand_recurrence(start, end, rec, tz)
    conflicts = find_conflicts(db, p.org_id, windows, body.assignee_ids, body.studio_id)
    raise_if_conflicts(conflicts, body.allow_employee_conflicts)
    data = body.model_dump(exclude={"assignee_ids", "recurrence", "allow_employee_conflicts", "start_at", "end_at", "deadline"})
    parent = None
    created = []
    for i, (s, e) in enumerate(windows):
        ev = Event(organization_id=p.org_id, code=_next_code(db, p.org_id), start_at=s.astimezone(tz), end_at=e.astimezone(tz),
                   deadline=ensure_aware(body.deadline, tz), recurrence=rec if i == 0 else None,
                   parent_event_id=parent.id if parent else None, created_by=p.id, **data)
        db.add(ev)
        db.flush()
        for aid in body.assignee_ids:
            db.add(EventAssignment(organization_id=p.org_id, event_id=ev.id, profile_id=aid))
        _sync_booking(db, ev, p.id)
        parent = parent or ev
        created.append(ev)
    first = created[0]
    if conflicts["employee"]:
        audit(db, p.org_id, p.id, "event.conflict_overridden", "event", first.id, branch_id=first.branch_id,
              summary=f"{len(conflicts['employee'])} employee clash(es) accepted", after={"conflicts": conflicts["employee"]})
    audit(db, p.org_id, p.id, "event.created", "event", first.id, branch_id=first.branch_id,
          summary=f"{first.title} ({len(created)} occurrence{'s' if len(created) > 1 else ''})", ip=client_ip(request))
    notify(db, org_id=p.org_id, event_type="event_scheduled", recipients=body.assignee_ids, title=f"New event: {first.title}",
           body=f"{first.start_at.astimezone(tz):%a %d %b %H:%M}" + (f" (+{len(created) - 1} more)" if len(created) > 1 else ""),
           idem=f"event-created:{first.id}", link=f"/events/{first.id}", entity_type="event", entity_id=first.id, branch_id=first.branch_id,
           **event_whatsapp(first.title, f"{first.start_at.astimezone(tz):%a %d %b, %I:%M %p}", first.venue or first.branch.name))
    db.commit()
    db.refresh(first)
    return ser.event(first) | {"occurrences_created": len(created)}


@router.patch("/{event_id}")
def update_event(event_id: uuid.UUID, body: EventPatch, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    ev = db.scalar(select(Event).where(Event.id == event_id, *p.events_clause()))
    if not ev:
        raise HTTPException(404, "Event not found")
    p.ensure_manage(ev.branch_id, body.department_id or ev.department_id)
    tz = org_tz(db, p.org_id)
    targets = [ev]
    if body.apply_to_series:
        root = ev.parent_event_id or ev.id
        targets = db.scalars(select(Event).where((Event.parent_event_id == root) | (Event.id == root), Event.deleted_at.is_(None),
                                                 Event.start_at >= ev.start_at)).all()
    data = body.model_dump(exclude_unset=True, exclude={"assignee_ids", "allow_employee_conflicts", "apply_to_series"})
    for k in ("start_at", "end_at", "deadline"):
        if k in data:
            data[k] = ensure_aware(data[k], tz)
    if body.apply_to_series and ("start_at" in data or "end_at" in data):
        raise HTTPException(422, "Change times one occurrence at a time; series updates support other fields only")
    _validate_refs(db, p, ev.branch_id, data.get("department_id", ev.department_id), data.get("studio_id", ev.studio_id), None,
                   body.assignee_ids or [])
    assignees = body.assignee_ids if body.assignee_ids is not None else None
    for t in targets:
        new_start, new_end = data.get("start_at", t.start_at), data.get("end_at", t.end_at)
        if new_end <= new_start:
            raise HTTPException(422, "end_at must be after start_at")
        people = assignees if assignees is not None else [a.profile_id for a in t.assignments]
        if data.get("status") != "cancelled":
            c = find_conflicts(db, p.org_id, [(new_start, new_end)], people, data.get("studio_id", t.studio_id), {t.id})
            raise_if_conflicts(c, body.allow_employee_conflicts)
    changed_people: set = set()
    for t in targets:
        before = snapshot(t, list(data))
        for k, v in data.items():
            setattr(t, k, v)
        if assignees is not None:
            current = {a.profile_id for a in t.assignments}
            for a in list(t.assignments):
                if a.profile_id not in assignees:
                    db.delete(a)
            for aid in set(assignees) - current:
                db.add(EventAssignment(organization_id=p.org_id, event_id=t.id, profile_id=aid))
            changed_people |= set(assignees)
        t.reminder_sent_at = None if "start_at" in data else t.reminder_sent_at
        db.flush()
        _sync_booking(db, t, p.id)
        audit(db, p.org_id, p.id, "event.updated", "event", t.id, branch_id=t.branch_id, before=before, after=data)
    recipients = changed_people | {a.profile_id for a in ev.assignments}
    notify(db, org_id=p.org_id, event_type="event_changed", recipients=recipients, title=f"Event updated: {ev.title}",
           body=f"{ev.start_at.astimezone(tz):%a %d %b %H:%M} - status {ev.status}", idem=f"event-changed:{ev.id}:{utcnow().isoformat()}",
           link=f"/events/{ev.id}", entity_type="event", entity_id=ev.id, branch_id=ev.branch_id)
    db.commit()
    db.refresh(ev)
    return ser.event(ev) | {"updated_occurrences": len(targets)}


@router.delete("/{event_id}")
def delete_event(event_id: uuid.UUID, series: bool = False, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    ev = db.scalar(select(Event).where(Event.id == event_id, *p.events_clause()))
    if not ev:
        raise HTTPException(404, "Event not found")
    p.ensure_manage(ev.branch_id, ev.department_id)
    targets = [ev]
    if series:
        root = ev.parent_event_id or ev.id
        targets = db.scalars(select(Event).where((Event.parent_event_id == root) | (Event.id == root), Event.deleted_at.is_(None))).all()
    for t in targets:
        t.deleted_at = utcnow()
        t.status = "cancelled"
        _sync_booking(db, t, p.id)
        audit(db, p.org_id, p.id, "event.deleted", "event", t.id, branch_id=t.branch_id, summary=t.title)
    db.commit()
    return {"ok": True, "deleted": len(targets)}


@router.post("/{event_id}/milestones", status_code=201)
def add_event_milestone(event_id: uuid.UUID, body: MilestoneIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    ev = db.scalar(select(Event).where(Event.id == event_id, *p.events_clause()))
    if not ev:
        raise HTTPException(404, "Event not found")
    p.ensure_manage(ev.branch_id, ev.department_id)
    tz = org_tz(db, p.org_id)
    due = datetime.combine(body.due_date, datetime.min.time(), tzinfo=tz) if body.due_date else None
    m = EventMilestone(organization_id=p.org_id, event_id=ev.id, title=body.title, due_at=due, status=body.status)
    db.add(m)
    db.commit()
    return {"id": str(m.id), "title": m.title, "status": m.status}
