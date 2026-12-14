import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import get_principal, require_roles
from app.core.permissions import Principal
from app.models import Branch, Role, Studio, StudioBooking
from app.routers._common import get_or_404
from app.schemas import ser
from app.schemas.inputs import BookingIn, MaintenanceIn, StudioIn, StudioPatch
from app.services.audit import audit
from app.services.scheduling import find_conflicts, raise_if_conflicts
from app.services.timeutil import ensure_aware, local_now, org_tz

router = APIRouter(prefix="/api/studios", tags=["studios"])
STUDIO_ADMIN = require_roles(Role.OWNER, Role.BRANCH_MANAGER, Role.RECEPTIONIST)


def _studio(db: Session, p: Principal, sid: uuid.UUID) -> Studio:
    s = get_or_404(db, Studio, sid, p.org_id, "Studio")
    p.ensure_branch(s.branch_id)
    return s


@router.get("")
def list_studios(branch_id: uuid.UUID | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = select(Studio).where(Studio.organization_id == p.org_id, Studio.deleted_at.is_(None), p.branch_clause(Studio.branch_id))
    if branch_id:
        q = q.where(Studio.branch_id == branch_id)
    tz = org_tz(db, p.org_id)
    now = local_now(tz)
    out = []
    for s in db.scalars(q.order_by(Studio.name)):
        busy = db.scalar(select(StudioBooking).where(StudioBooking.studio_id == s.id, StudioBooking.status == "confirmed",
                                                     StudioBooking.start_at <= now, StudioBooking.end_at > now))
        out.append(ser.studio(s) | {"occupied_now": ser.booking(busy) if busy else None})
    return out


@router.post("", status_code=201)
def create_studio(body: StudioIn, p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER)), db: Session = Depends(get_db)):
    get_or_404(db, Branch, body.branch_id, p.org_id, "Branch")
    p.ensure_branch(body.branch_id)
    s = Studio(organization_id=p.org_id, **body.model_dump())
    db.add(s)
    db.flush()
    audit(db, p.org_id, p.id, "studio.created", "studio", s.id, branch_id=s.branch_id, summary=s.name)
    db.commit()
    return ser.studio(s)


@router.patch("/{studio_id}")
def update_studio(studio_id: uuid.UUID, body: StudioPatch, p: Principal = Depends(STUDIO_ADMIN), db: Session = Depends(get_db)):
    s = _studio(db, p, studio_id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(s, k, v)
    audit(db, p.org_id, p.id, "studio.updated", "studio", s.id, branch_id=s.branch_id, after=data)
    db.commit()
    return ser.studio(s)


@router.post("/{studio_id}/maintenance", status_code=201)
def add_maintenance(studio_id: uuid.UUID, body: MaintenanceIn, p: Principal = Depends(STUDIO_ADMIN), db: Session = Depends(get_db)):
    s = _studio(db, p, studio_id)
    entry = {"date": (body.date or local_now(org_tz(db, p.org_id)).date()).isoformat(), "note": body.note, "by": p.profile.full_name}
    s.maintenance_log = [*(s.maintenance_log or []), entry]
    audit(db, p.org_id, p.id, "studio.maintenance", "studio", s.id, branch_id=s.branch_id, summary=body.note[:200])
    db.commit()
    return ser.studio(s)


@router.get("/bookings")
def list_bookings(start: datetime | None = None, end: datetime | None = None, studio_id: uuid.UUID | None = None,
                  branch_id: uuid.UUID | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    tz = org_tz(db, p.org_id)
    q = select(StudioBooking).where(StudioBooking.organization_id == p.org_id, StudioBooking.status == "confirmed",
                                    p.branch_clause(StudioBooking.branch_id))
    if start:
        q = q.where(StudioBooking.end_at >= ensure_aware(start, tz))
    if end:
        q = q.where(StudioBooking.start_at <= ensure_aware(end, tz))
    if studio_id:
        q = q.where(StudioBooking.studio_id == studio_id)
    if branch_id:
        q = q.where(StudioBooking.branch_id == branch_id)
    return [ser.booking(b) for b in db.scalars(q.order_by(StudioBooking.start_at).limit(1000))]


@router.post("/{studio_id}/bookings", status_code=201)
def create_booking(studio_id: uuid.UUID, body: BookingIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    s = _studio(db, p, studio_id)
    if not (p.can_front_desk(s.branch_id) or p.can_manage(s.branch_id)):
        raise HTTPException(403, "Not allowed to book studios in this branch")
    if s.status == "inactive":
        raise HTTPException(409, "Studio is inactive")
    tz = org_tz(db, p.org_id)
    start, end = ensure_aware(body.start_at, tz), ensure_aware(body.end_at, tz)
    raise_if_conflicts(find_conflicts(db, p.org_id, [(start, end)], [], s.id), allow_employee_conflicts=False)
    b = StudioBooking(organization_id=p.org_id, studio_id=s.id, branch_id=s.branch_id, booked_by=p.id, title=body.title,
                      booking_type=body.booking_type, start_at=start, end_at=end, notes=body.notes)
    db.add(b)
    db.flush()
    audit(db, p.org_id, p.id, "studio.booked", "studio_booking", b.id, branch_id=s.branch_id, summary=f"{s.name}: {body.title}")
    db.commit()
    return ser.booking(b)


@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    b = get_or_404(db, StudioBooking, booking_id, p.org_id, "Booking")
    if b.event_id:
        raise HTTPException(409, "This booking belongs to an event; edit or cancel the event instead")
    if not (p.can_front_desk(b.branch_id) or p.can_manage(b.branch_id)):
        raise HTTPException(403, "Not allowed")
    b.status = "cancelled"
    audit(db, p.org_id, p.id, "studio.booking_cancelled", "studio_booking", b.id, branch_id=b.branch_id, summary=b.title)
    db.commit()
    return {"ok": True}


@router.get("/{studio_id}/availability")
def availability(studio_id: uuid.UUID, day: date, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    s = _studio(db, p, studio_id)
    from app.services.timeutil import local_day_bounds
    d0, d1 = local_day_bounds(org_tz(db, p.org_id), day)
    rows = db.scalars(select(StudioBooking).where(StudioBooking.studio_id == s.id, StudioBooking.status == "confirmed",
                                                  StudioBooking.start_at < d1, StudioBooking.end_at > d0).order_by(StudioBooking.start_at)).all()
    return {"studio": ser.studio(s), "day": day.isoformat(), "bookings": [ser.booking(b) for b in rows]}
