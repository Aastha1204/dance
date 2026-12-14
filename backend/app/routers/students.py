"""Reception: students, batches, memberships, payments and attendance (QR + manual + reconciliation)."""
import calendar
import secrets
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.db import get_db, utcnow
from app.core.deps import FRONT_DESK_ROLES, get_principal, require_roles
from app.core.permissions import Principal
from app.models import (
    AttendanceCorrection,
    AttendanceRecord,
    BatchEnrollment,
    Branch,
    Membership,
    Payment,
    Profile,
    Role,
    Student,
    StudentBatch,
    Studio,
)
from app.routers._common import PageParams, client_ip, get_or_404, paginate
from app.schemas import ser
from app.schemas.inputs import (
    BatchIn,
    BatchPatch,
    BulkMarkIn,
    CheckInIn,
    EnrollIn,
    MarkIn,
    MembershipIn,
    PaymentIn,
    StudentIn,
    StudentPatch,
)
from app.services import analytics, attendance
from app.services.audit import audit, snapshot
from app.services.timeutil import local_now, org_tz

router = APIRouter(prefix="/api", tags=["reception & attendance"])
FRONT_DESK = require_roles(*FRONT_DESK_ROLES)


def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def _student(db: Session, p: Principal, sid: uuid.UUID) -> Student:
    s = db.scalar(select(Student).where(Student.id == sid, *p.students_clause()))
    if not s:
        raise HTTPException(404, "Student not found")
    return s


def _batch(db: Session, p: Principal, bid: uuid.UUID) -> StudentBatch:
    b = db.scalar(select(StudentBatch).where(StudentBatch.id == bid, *p.batches_clause()))
    if not b:
        raise HTTPException(404, "Batch not found")
    return b


def _enroll(db: Session, p: Principal, student: Student, batch: StudentBatch) -> None:
    if batch.branch_id != student.branch_id:
        raise HTTPException(422, "Batch belongs to a different branch")
    existing = db.scalar(select(BatchEnrollment).where(BatchEnrollment.batch_id == batch.id, BatchEnrollment.student_id == student.id))
    if existing:
        existing.status = "active"
        return
    count = db.scalar(select(func.count()).select_from(BatchEnrollment).where(BatchEnrollment.batch_id == batch.id,
                                                                              BatchEnrollment.status == "active")) or 0
    if count >= batch.capacity:
        raise HTTPException(409, f"Batch {batch.name} is full ({batch.capacity})")
    db.add(BatchEnrollment(organization_id=p.org_id, batch_id=batch.id, student_id=student.id, enrolled_on=local_now(org_tz(db, p.org_id)).date()))


# ================================================================ students
@router.get("/students")
def list_students(q: str | None = None, branch_id: uuid.UUID | None = None, batch_id: uuid.UUID | None = None, status: str | None = None,
                  fee_status: str | None = None, params: PageParams = Depends(), p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    query = select(Student).where(*p.students_clause())
    if q:
        query = query.where(or_(Student.full_name.ilike(f"%{q}%"), Student.phone.ilike(f"%{q}%"), Student.parent_phone.ilike(f"%{q}%")))
    if branch_id:
        query = query.where(Student.branch_id == branch_id)
    if batch_id:
        query = query.where(Student.id.in_(select(BatchEnrollment.student_id).where(BatchEnrollment.batch_id == batch_id,
                                                                                    BatchEnrollment.status == "active")))
    if status:
        query = query.where(Student.status == status)
    if fee_status == "pending":
        query = query.where(Student.id.in_(select(Payment.student_id).where(Payment.status.in_(["pending", "overdue"]))))
    today = local_now(org_tz(db, p.org_id)).date()

    def row(s):
        m = db.scalar(select(Membership).where(Membership.student_id == s.id).order_by(Membership.end_date.desc()).limit(1))
        pending = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.student_id == s.id,
                                                                                    Payment.status.in_(["pending", "overdue"])))
        return ser.student(s) | {"membership": ser.membership(m) | {"days_left": (m.end_date - today).days} if m else None,
                                 "fee_due": float(pending or 0)}
    return paginate(db, query.order_by(Student.full_name), params, row)


@router.get("/students/{student_id}")
def get_student(student_id: uuid.UUID, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    s = _student(db, p, student_id)
    memberships = db.scalars(select(Membership).where(Membership.student_id == s.id).order_by(Membership.start_date.desc())).all()
    payments = db.scalars(select(Payment).where(Payment.student_id == s.id).order_by(Payment.paid_on.desc().nulls_last())).all()
    att = db.scalars(select(AttendanceRecord).where(AttendanceRecord.student_id == s.id).order_by(AttendanceRecord.session_date.desc()).limit(90)).all()
    n = len(att)
    attended = sum(1 for a in att if a.status in ("present", "late"))
    return ser.student(s, with_qr=True) | {
        "memberships": [ser.membership(m) for m in memberships],
        "payments": [ser.payment(x) for x in payments],
        "attendance": [ser.attendance(a) for a in att],
        "attendance_pct": round(100 * attended / n, 1) if n else None,
    }


@router.post("/students", status_code=201)
def register_student(body: StudentIn, request: Request, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    get_or_404(db, Branch, body.branch_id, p.org_id, "Branch")
    p.ensure_front_desk(body.branch_id)
    today = local_now(org_tz(db, p.org_id)).date()
    s = Student(organization_id=p.org_id, branch_id=body.branch_id, full_name=body.full_name, phone=body.phone, email=body.email,
                date_of_birth=body.date_of_birth, parent_name=body.parent_name, parent_phone=body.parent_phone, notes=body.notes,
                qr_token=secrets.token_urlsafe(18), joined_on=today, created_by=p.id)
    db.add(s)
    db.flush()
    for bid in body.batch_ids:
        _enroll(db, p, s, _batch(db, p, bid))
    if body.membership_plan:
        months = body.membership_months or 1
        fee = body.fee_amount or 0
        m = Membership(organization_id=p.org_id, student_id=s.id, branch_id=s.branch_id, plan_name=body.membership_plan, start_date=today,
                       end_date=add_months(today, months) - timedelta(days=1), fee_amount=fee)
        db.add(m)
        db.flush()
        if fee:
            paid = body.payment_status == "paid"
            db.add(Payment(organization_id=p.org_id, branch_id=s.branch_id, student_id=s.id, membership_id=m.id, amount=fee,
                           paid_on=today if paid else None, due_on=today, method=body.payment_method if paid else None,
                           status="paid" if paid else "pending", recorded_by=p.id))
    audit(db, p.org_id, p.id, "student.registered", "student", s.id, branch_id=s.branch_id, summary=s.full_name, ip=client_ip(request))
    db.commit()
    db.refresh(s)
    return ser.student(s, with_qr=True)


@router.patch("/students/{student_id}")
def update_student(student_id: uuid.UUID, body: StudentPatch, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    s = _student(db, p, student_id)
    data = body.model_dump(exclude_unset=True)
    before = snapshot(s, list(data))
    for k, v in data.items():
        setattr(s, k, v)
    audit(db, p.org_id, p.id, "student.updated", "student", s.id, branch_id=s.branch_id, before=before, after=data)
    db.commit()
    return ser.student(s)


@router.delete("/students/{student_id}")
def delete_student(student_id: uuid.UUID, p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER)), db: Session = Depends(get_db)):
    s = _student(db, p, student_id)
    s.deleted_at = utcnow()
    s.status = "inactive"
    audit(db, p.org_id, p.id, "student.deleted", "student", s.id, branch_id=s.branch_id, summary=s.full_name)
    db.commit()
    return {"ok": True}


@router.post("/students/{student_id}/regenerate-qr")
def regenerate_qr(student_id: uuid.UUID, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    s = _student(db, p, student_id)
    s.qr_token = secrets.token_urlsafe(18)
    audit(db, p.org_id, p.id, "student.qr_regenerated", "student", s.id, branch_id=s.branch_id)
    db.commit()
    return {"qr_token": s.qr_token}


@router.post("/students/{student_id}/enrollments", status_code=201)
def enroll(student_id: uuid.UUID, body: EnrollIn, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    s = _student(db, p, student_id)
    _enroll(db, p, s, _batch(db, p, body.batch_id))
    audit(db, p.org_id, p.id, "student.enrolled", "student", s.id, branch_id=s.branch_id, summary=str(body.batch_id))
    db.commit()
    db.refresh(s)
    return ser.student(s)


@router.delete("/students/{student_id}/enrollments/{batch_id}")
def unenroll(student_id: uuid.UUID, batch_id: uuid.UUID, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    s = _student(db, p, student_id)
    e = db.scalar(select(BatchEnrollment).where(BatchEnrollment.student_id == s.id, BatchEnrollment.batch_id == batch_id))
    if e:
        e.status = "left"
        audit(db, p.org_id, p.id, "student.unenrolled", "student", s.id, branch_id=s.branch_id, summary=str(batch_id))
    db.commit()
    return {"ok": True}


@router.post("/students/{student_id}/memberships", status_code=201)
def add_membership(student_id: uuid.UUID, body: MembershipIn, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    s = _student(db, p, student_id)
    m = Membership(organization_id=p.org_id, student_id=s.id, branch_id=s.branch_id, **body.model_dump())
    db.add(m)
    audit(db, p.org_id, p.id, "membership.created", "student", s.id, branch_id=s.branch_id, summary=body.plan_name)
    db.commit()
    return ser.membership(m)


@router.post("/payments", status_code=201)
def record_payment(body: PaymentIn, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    branch_id = body.branch_id
    if body.student_id:
        branch_id = _student(db, p, body.student_id).branch_id
    if not branch_id:
        raise HTTPException(422, "branch_id or student_id required")
    p.ensure_front_desk(branch_id)
    if body.direction == "expense" and p.role == Role.RECEPTIONIST:
        raise HTTPException(403, "Receptionists can record income only")
    x = Payment(organization_id=p.org_id, recorded_by=p.id, **body.model_dump() | {"branch_id": branch_id})
    if x.status == "paid" and not x.paid_on:
        x.paid_on = local_now(org_tz(db, p.org_id)).date()
    db.add(x)
    db.flush()
    audit(db, p.org_id, p.id, "payment.recorded", "payment", x.id, branch_id=branch_id, summary=f"{x.direction} {x.amount} {x.status}")
    db.commit()
    return ser.payment(x)


@router.post("/payments/{payment_id}/mark-paid")
def mark_paid(payment_id: uuid.UUID, method: str = "cash", p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    x = get_or_404(db, Payment, payment_id, p.org_id, "Payment")
    p.ensure_front_desk(x.branch_id)
    x.status, x.method, x.paid_on = "paid", method, local_now(org_tz(db, p.org_id)).date()
    audit(db, p.org_id, p.id, "payment.paid", "payment", x.id, branch_id=x.branch_id, summary=f"{x.amount} via {method}")
    db.commit()
    return ser.payment(x)


# ================================================================ batches
@router.get("/batches")
def list_batches(branch_id: uuid.UUID | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = select(StudentBatch).where(*p.batches_clause())
    if branch_id:
        q = q.where(StudentBatch.branch_id == branch_id)
    rows = db.scalars(q.order_by(StudentBatch.start_time)).all()
    counts = dict(db.execute(select(BatchEnrollment.batch_id, func.count()).where(BatchEnrollment.status == "active")
                             .group_by(BatchEnrollment.batch_id)).all())
    return [ser.batch(b, counts.get(b.id, 0)) for b in rows]


@router.get("/batches/{batch_id}")
def get_batch(batch_id: uuid.UUID, session_date: date | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    b = _batch(db, p, batch_id)
    tz = org_tz(db, p.org_id)
    day = session_date or local_now(tz).date()
    enrolls = db.scalars(select(BatchEnrollment).where(BatchEnrollment.batch_id == b.id, BatchEnrollment.status == "active")).all()
    recs = {r.student_id: r for r in db.scalars(select(AttendanceRecord).where(AttendanceRecord.batch_id == b.id,
                                                                               AttendanceRecord.session_date == day))}
    opens, end, closes = attendance.session_window(b, day, tz)
    now = local_now(tz)
    return ser.batch(b, len(enrolls)) | {
        "session_date": day.isoformat(),
        "has_class": day.weekday() in (b.class_days or []),
        "window": {"check_in_opens": opens.isoformat(), "class_ends": end.isoformat(), "closes": closes.isoformat(),
                   "state": "upcoming" if now < opens else "open" if now <= end else "grace" if now < closes else "closed"},
        "roster": [{"student": ser.ref(e.student), "phone": e.student.phone, "status": recs[e.student_id].status if e.student_id in recs else None,
                    "source": recs[e.student_id].source if e.student_id in recs else None,
                    "check_in_at": recs[e.student_id].check_in_at.isoformat() if e.student_id in recs and recs[e.student_id].check_in_at else None}
                   for e in sorted(enrolls, key=lambda e: e.student.full_name)],
    }


@router.post("/batches", status_code=201)
def create_batch(body: BatchIn, p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER, Role.RECEPTIONIST)),
                 db: Session = Depends(get_db)):
    p.ensure_front_desk(body.branch_id)
    if body.studio_id:
        st = get_or_404(db, Studio, body.studio_id, p.org_id, "Studio")
        if st.branch_id != body.branch_id:
            raise HTTPException(422, "Studio belongs to another branch")
    if body.instructor_id:
        get_or_404(db, Profile, body.instructor_id, p.org_id, "Instructor")
    if db.scalar(select(StudentBatch.id).where(StudentBatch.branch_id == body.branch_id, StudentBatch.name == body.name,
                                               StudentBatch.deleted_at.is_(None))):
        raise HTTPException(409, "A batch with this name already exists in the branch")
    b = StudentBatch(organization_id=p.org_id, **body.model_dump())
    db.add(b)
    db.flush()
    audit(db, p.org_id, p.id, "batch.created", "student_batch", b.id, branch_id=b.branch_id, summary=b.name)
    db.commit()
    db.refresh(b)
    return ser.batch(b, 0)


@router.patch("/batches/{batch_id}")
def update_batch(batch_id: uuid.UUID, body: BatchPatch, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    b = _batch(db, p, batch_id)
    p.ensure_front_desk(b.branch_id)
    data = body.model_dump(exclude_unset=True)
    before = snapshot(b, list(data))
    for k, v in data.items():
        setattr(b, k, v)
    if b.end_time <= b.start_time:
        raise HTTPException(422, "end_time must be after start_time")
    audit(db, p.org_id, p.id, "batch.updated", "student_batch", b.id, branch_id=b.branch_id, before=before, after=data)
    db.commit()
    return ser.batch(b)


@router.delete("/batches/{batch_id}")
def delete_batch(batch_id: uuid.UUID, p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER)), db: Session = Depends(get_db)):
    b = _batch(db, p, batch_id)
    b.deleted_at, b.is_active = utcnow(), False
    audit(db, p.org_id, p.id, "batch.deleted", "student_batch", b.id, branch_id=b.branch_id, summary=b.name)
    db.commit()
    return {"ok": True}


# ================================================================ attendance
@router.post("/attendance/check-in", status_code=201)
def qr_check_in(body: CheckInIn, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    rec = attendance.check_in(db, p, body.qr_token, body.batch_id)
    audit(db, p.org_id, p.id, "attendance.check_in", "attendance_record", rec.id, branch_id=rec.branch_id,
          summary=f"{rec.student.full_name if rec.student else ''} {rec.status}")
    db.commit()
    db.refresh(rec)
    return ser.attendance(rec) | {"message": f"{rec.student.full_name} checked in to {rec.batch.name} ({rec.status})"}


@router.post("/attendance/mark")
def mark_attendance(body: MarkIn, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    b = _batch(db, p, body.batch_id)
    rec = attendance.mark(db, p, b, body.student_id, body.session_date, body.status, body.reason)
    db.commit()
    db.refresh(rec)
    return ser.attendance(rec)


@router.post("/attendance/bulk-mark")
def bulk_mark(body: BulkMarkIn, p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    b = _batch(db, p, body.batch_id)
    out = []
    for m in body.marks:
        st = m.get("status")
        if st not in ("present", "late", "absent"):
            raise HTTPException(422, f"Invalid status {st}")
        out.append(attendance.mark(db, p, b, uuid.UUID(str(m["student_id"])), body.session_date, st, body.reason))
    db.commit()
    return {"updated": len(out)}


@router.get("/attendance")
def list_attendance(session_date: date | None = None, batch_id: uuid.UUID | None = None, status: str | None = None,
                    student_id: uuid.UUID | None = None, params: PageParams = Depends(), p: Principal = Depends(FRONT_DESK),
                    db: Session = Depends(get_db)):
    q = select(AttendanceRecord).where(AttendanceRecord.organization_id == p.org_id, p.branch_clause(AttendanceRecord.branch_id))
    if session_date:
        q = q.where(AttendanceRecord.session_date == session_date)
    if batch_id:
        q = q.where(AttendanceRecord.batch_id == batch_id)
    if status:
        q = q.where(AttendanceRecord.status == status)
    if student_id:
        q = q.where(AttendanceRecord.student_id == student_id)
    return paginate(db, q.order_by(AttendanceRecord.session_date.desc(), AttendanceRecord.check_in_at.desc()), params, ser.attendance)


@router.get("/attendance/corrections")
def list_corrections(params: PageParams = Depends(), p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    q = (select(AttendanceCorrection).join(AttendanceRecord, AttendanceRecord.id == AttendanceCorrection.attendance_id)
         .where(AttendanceCorrection.organization_id == p.org_id, p.branch_clause(AttendanceRecord.branch_id)))
    names = {x.id: x.full_name for x in db.scalars(select(Profile).where(Profile.organization_id == p.org_id))}

    def row(c):
        r = db.get(AttendanceRecord, c.attendance_id)
        return {"id": str(c.id), "student": r.student.full_name, "batch": r.batch.name, "session_date": r.session_date.isoformat(),
                "old_status": c.old_status, "new_status": c.new_status, "reason": c.reason, "corrected_by": names.get(c.corrected_by),
                "at": c.created_at.isoformat()}
    return paginate(db, q.order_by(AttendanceCorrection.created_at.desc()), params, row)


@router.post("/attendance/reconcile")
def run_reconcile(p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    """Manually trigger absence reconciliation (also runs automatically every 10 minutes)."""
    res = attendance.reconcile(db, p.org_id)
    db.commit()
    return res


@router.get("/attendance/summary")
def attendance_summary(start: date | None = None, end: date | None = None, batch_id: uuid.UUID | None = None,
                       branch_id: uuid.UUID | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    today = local_now(org_tz(db, p.org_id)).date()
    data = analytics.attendance_summary(db, p, start or today, end or start or today, batch_id, branch_id)
    data["repeated_absences"] = analytics.repeated_absences(db, p)
    data["low_attendance"] = analytics.low_attendance_students(db, p)["students"][:20]
    return data


@router.get("/reception/dashboard")
def reception_dashboard(p: Principal = Depends(FRONT_DESK), db: Session = Depends(get_db)):
    tz = org_tz(db, p.org_id)
    today = local_now(tz).date()
    batches = db.scalars(select(StudentBatch).where(*p.batches_clause(), StudentBatch.is_active.is_(True))).all()
    todays = [b for b in batches if today.weekday() in (b.class_days or [])]
    return {
        "today": today.isoformat(),
        "attendance_today": analytics.attendance_summary(db, p, today, today),
        "todays_batches": [get_batch(b.id, today, p, db) for b in sorted(todays, key=lambda b: b.start_time)],
        "expiring_memberships": analytics.expiring_memberships(db, p, 14),
        "pending_fees": db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.organization_id == p.org_id, p.branch_clause(Payment.branch_id), Payment.status.in_(["pending", "overdue"]),
            Payment.direction == "income")) or 0,
        "active_students": db.scalar(select(func.count()).select_from(Student).where(*p.students_clause(), Student.status == "active")),
    }
