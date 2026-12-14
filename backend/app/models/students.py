import uuid
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Index, Integer, Numeric, String, Text, Time, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UTCDateTime
from app.models.base import OrgMixin, SoftDeleteMixin, TimestampMixin, uuid_pk


class Student(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "students"
    __table_args__ = (Index("ix_students_branch_name", "branch_id", "full_name"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="RESTRICT"), index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(200))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    parent_name: Mapped[str | None] = mapped_column(String(160))
    parent_phone: Mapped[str | None] = mapped_column(String(32))
    qr_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|inactive
    joined_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))

    branch = relationship("Branch", lazy="joined")
    enrollments = relationship("BatchEnrollment", back_populates="student", lazy="selectin")


class StudentBatch(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "student_batches"
    __table_args__ = (UniqueConstraint("branch_id", "name", name="uq_batch_branch_name"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    dance_style: Mapped[str] = mapped_column(String(80))
    level: Mapped[str | None] = mapped_column(String(40))
    instructor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    studio_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("studios.id", ondelete="SET NULL"))
    class_days: Mapped[list] = mapped_column(JSON, default=list)  # ISO weekday numbers, Monday=0
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    capacity: Mapped[int] = mapped_column(Integer, default=25)
    grace_minutes: Mapped[int | None] = mapped_column(Integer)  # override of ATTENDANCE_GRACE_MINUTES
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    branch = relationship("Branch", lazy="joined")
    instructor = relationship("Profile", lazy="joined")
    studio = relationship("Studio", lazy="joined")


class BatchEnrollment(Base, OrgMixin, TimestampMixin):
    __tablename__ = "batch_enrollments"
    __table_args__ = (UniqueConstraint("batch_id", "student_id", name="uq_batch_enrollment"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("student_batches.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("students.id", ondelete="CASCADE"), index=True)
    enrolled_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|left

    student = relationship("Student", back_populates="enrollments")
    batch = relationship("StudentBatch", lazy="joined")


class AttendanceRecord(Base, OrgMixin, TimestampMixin):
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("batch_id", "student_id", "session_date", name="uq_attendance_session"),
        Index("ix_attendance_branch_date", "branch_id", "session_date"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("student_batches.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("students.id", ondelete="CASCADE"), index=True)
    session_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(10))
    source: Mapped[str] = mapped_column(String(20))  # qr|manual|auto_reconcile
    check_in_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))

    student = relationship("Student", lazy="joined")
    batch = relationship("StudentBatch", lazy="joined")


class AttendanceCorrection(Base, OrgMixin, TimestampMixin):
    __tablename__ = "attendance_corrections"
    id: Mapped[uuid.UUID] = uuid_pk()
    attendance_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("attendance_records.id", ondelete="CASCADE"), index=True)
    old_status: Mapped[str] = mapped_column(String(10))
    new_status: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str | None] = mapped_column(Text)
    corrected_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))


class Membership(Base, OrgMixin, TimestampMixin):
    __tablename__ = "memberships"
    __table_args__ = (Index("ix_memberships_end", "organization_id", "end_date"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    student_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("students.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    plan_name: Mapped[str] = mapped_column(String(120))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    fee_amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|expired|cancelled
    expiry_notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    student = relationship("Student", lazy="joined")


class Payment(Base, OrgMixin, TimestampMixin):
    __tablename__ = "payments"
    __table_args__ = (Index("ix_payments_branch_date", "branch_id", "paid_on"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    student_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("students.id", ondelete="SET NULL"), index=True)
    membership_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("memberships.id", ondelete="SET NULL"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="SET NULL"))
    direction: Mapped[str] = mapped_column(String(10), default="income")  # income|expense
    category: Mapped[str] = mapped_column(String(40), default="membership_fee")
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    paid_on: Mapped[date | None] = mapped_column(Date)
    due_on: Mapped[date | None] = mapped_column(Date)
    method: Mapped[str | None] = mapped_column(String(20))  # cash|upi|card|bank
    status: Mapped[str] = mapped_column(String(20), default="paid")  # paid|pending|overdue
    reference: Mapped[str | None] = mapped_column(String(120))
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
