import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.permissions import Principal
from app.models import (
    AttendanceCorrection,
    AttendanceRecord,
    BatchEnrollment,
    Profile,
    Role,
    Student,
    StudentBatch,
    UserBranchRole,
)
from app.services.audit import audit
from app.services.notifications import notify
from app.services.timeutil import combine_local, local_now, org_tz

EARLY_CHECKIN_MINUTES = 30


def session_window(batch: StudentBatch, day: date, tz) -> tuple[datetime, datetime, datetime]:
    """(check-in opens, class end, attendance window closes) in local tz."""
    start = combine_local(day, batch.start_time, tz)
    end = combine_local(day, batch.end_time, tz)
    grace = batch.grace_minutes if batch.grace_minutes is not None else settings.ATTENDANCE_GRACE_MINUTES
    return start - timedelta(minutes=EARLY_CHECKIN_MINUTES), end, end + timedelta(minutes=grace)


def check_in(db: Session, principal: Principal, qr_token: str, batch_id: uuid.UUID | None, now: datetime | None = None) -> AttendanceRecord:
    student = db.scalar(select(Student).where(Student.qr_token == qr_token, Student.organization_id == principal.org_id,
                                              Student.deleted_at.is_(None)))
    if not student:
        raise HTTPException(404, "QR code not recognised")
    principal.ensure_front_desk(student.branch_id)
    if student.status != "active":
        raise HTTPException(422, f"{student.full_name} is not an active student")
    tz = org_tz(db, principal.org_id)
    now_local = local_now(tz, now)
    today = now_local.date()
    enrollments = db.scalars(select(BatchEnrollment).where(BatchEnrollment.student_id == student.id,
                                                           BatchEnrollment.status == "active")).all()
    batches = [e.batch for e in enrollments if e.batch and e.batch.is_active and e.batch.deleted_at is None]
    if batch_id:
        batches = [b for b in batches if b.id == batch_id]
        if not batches:
            raise HTTPException(422, f"{student.full_name} is not enrolled in the selected batch")
    in_session = []
    for b in batches:
        if today.weekday() not in (b.class_days or []):
            continue
        opens, end, _ = session_window(b, today, tz)
        if opens <= now_local <= end:
            in_session.append(b)
    if not in_session:
        raise HTTPException(422, f"No class is in session for {student.full_name} right now")
    batch = in_session[0]
    existing = db.scalar(select(AttendanceRecord).where(AttendanceRecord.batch_id == batch.id,
                                                        AttendanceRecord.student_id == student.id,
                                                        AttendanceRecord.session_date == today))
    if existing:
        raise HTTPException(409, {"message": f"{student.full_name} already checked in for {batch.name} today",
                                  "status": existing.status, "check_in_at": existing.check_in_at.isoformat() if existing.check_in_at else None})
    start_local = combine_local(today, batch.start_time, tz)
    status = "late" if now_local > start_local + timedelta(minutes=settings.LATE_AFTER_MINUTES) else "present"
    rec = AttendanceRecord(organization_id=principal.org_id, branch_id=batch.branch_id, batch_id=batch.id, student_id=student.id,
                           session_date=today, status=status, source="qr", check_in_at=now_local.astimezone(timezone.utc),
                           recorded_by=principal.id)
    db.add(rec)
    db.flush()
    return rec


def mark(db: Session, principal: Principal, batch: StudentBatch, student_id: uuid.UUID, session_date: date, status: str,
         reason: str | None) -> AttendanceRecord:
    principal.ensure_front_desk(batch.branch_id)
    enrolled = db.scalar(select(BatchEnrollment.id).where(BatchEnrollment.batch_id == batch.id, BatchEnrollment.student_id == student_id))
    if not enrolled:
        raise HTTPException(422, "Student is not enrolled in this batch")
    rec = db.scalar(select(AttendanceRecord).where(AttendanceRecord.batch_id == batch.id, AttendanceRecord.student_id == student_id,
                                                   AttendanceRecord.session_date == session_date))
    if rec:
        if rec.status != status:
            db.add(AttendanceCorrection(organization_id=principal.org_id, attendance_id=rec.id, old_status=rec.status,
                                        new_status=status, reason=reason, corrected_by=principal.id))
            audit(db, principal.org_id, principal.id, "attendance.corrected", "attendance_record", rec.id, branch_id=batch.branch_id,
                  summary=f"{rec.status} -> {status}", before={"status": rec.status}, after={"status": status, "reason": reason})
            rec.status = status
            rec.recorded_by = principal.id
        return rec
    rec = AttendanceRecord(organization_id=principal.org_id, branch_id=batch.branch_id, batch_id=batch.id, student_id=student_id,
                           session_date=session_date, status=status, source="manual", recorded_by=principal.id,
                           check_in_at=datetime.now(timezone.utc) if status != "absent" else None)
    db.add(rec)
    db.flush()
    audit(db, principal.org_id, principal.id, "attendance.marked", "attendance_record", rec.id, branch_id=batch.branch_id,
          summary=f"marked {status}")
    return rec


def reconcile(db: Session, org_id: uuid.UUID, now: datetime | None = None) -> dict:
    """Mark enrolled students without a verified record as absent once the attendance window has closed.

    Only today's and yesterday's sessions are considered, and only after class end + grace period.
    Idempotent: a session that already has a record for a student is never touched.
    """
    tz = org_tz(db, org_id)
    now_local = local_now(tz, now)
    result = {"sessions_closed": 0, "marked_absent": 0, "skipped_open_sessions": 0}
    batches = db.scalars(select(StudentBatch).where(StudentBatch.organization_id == org_id, StudentBatch.is_active.is_(True),
                                                    StudentBatch.deleted_at.is_(None))).all()
    for batch in batches:
        for day in (now_local.date() - timedelta(days=1), now_local.date()):
            if day.weekday() not in (batch.class_days or []):
                continue
            _, _, closes = session_window(batch, day, tz)
            if now_local < closes:
                result["skipped_open_sessions"] += 1
                continue
            enrolled = db.scalars(select(BatchEnrollment).where(BatchEnrollment.batch_id == batch.id, BatchEnrollment.status == "active",
                                                                BatchEnrollment.enrolled_on <= day)).all()
            have = set(db.scalars(select(AttendanceRecord.student_id).where(AttendanceRecord.batch_id == batch.id,
                                                                            AttendanceRecord.session_date == day)))
            absent_names = []
            for e in enrolled:
                if e.student_id in have or not e.student or e.student.status != "active":
                    continue
                db.add(AttendanceRecord(organization_id=org_id, branch_id=batch.branch_id, batch_id=batch.id, student_id=e.student_id,
                                        session_date=day, status="absent", source="auto_reconcile", recorded_by=None))
                absent_names.append(e.student.full_name)
            if enrolled:
                result["sessions_closed"] += 1
            if absent_names:
                result["marked_absent"] += len(absent_names)
                audit(db, org_id, None, "attendance.auto_reconciled", "student_batch", batch.id, branch_id=batch.branch_id,
                      summary=f"{len(absent_names)} absent on {day}", after={"students": absent_names})
                desk = db.scalars(select(Profile).join(UserBranchRole, UserBranchRole.profile_id == Profile.id).where(
                    UserBranchRole.branch_id == batch.branch_id, UserBranchRole.role.in_([Role.RECEPTIONIST, Role.BRANCH_MANAGER]))).all()
                notify(db, org_id=org_id, event_type="student_absent", recipients=desk,
                       title=f"{len(absent_names)} absent - {batch.name}",
                       body=f"{day:%d %b}: " + ", ".join(absent_names[:10]) + (" ..." if len(absent_names) > 10 else ""),
                       idem=f"absent:{batch.id}:{day}", link="/attendance", severity="warning", entity_type="student_batch",
                       entity_id=batch.id, branch_id=batch.branch_id)
            db.flush()
    return result
