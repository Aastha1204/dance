import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Float, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UTCDateTime
from app.models.base import OrgMixin, SoftDeleteMixin, TimestampMixin, uuid_pk


class Studio(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "studios"
    __table_args__ = (UniqueConstraint("branch_id", "name", name="uq_studio_branch_name"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    capacity: Mapped[int] = mapped_column(Integer, default=20)
    area_sqft: Mapped[float | None] = mapped_column(Float)
    hourly_rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    status: Mapped[str] = mapped_column(String(20), default="available")  # available|maintenance|inactive
    equipment: Mapped[list] = mapped_column(JSON, default=list)  # [{name, qty, condition}]
    maintenance_log: Mapped[list] = mapped_column(JSON, default=list)  # [{date, note, by}]

    branch = relationship("Branch", lazy="joined")


class Event(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_events_branch_start", "branch_id", "start_at"),
        UniqueConstraint("organization_id", "code", name="uq_event_code"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40), index=True)
    client_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("clients.id", ondelete="SET NULL"))
    client_name: Mapped[str | None] = mapped_column(String(200))
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="RESTRICT"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("departments.id", ondelete="SET NULL"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="SET NULL"), index=True)
    studio_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("studios.id", ondelete="SET NULL"))
    description: Mapped[str | None] = mapped_column(Text)
    venue: Mapped[str | None] = mapped_column(String(300))
    start_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    end_at: Mapped[datetime] = mapped_column(UTCDateTime)
    deadline: Mapped[datetime | None] = mapped_column(UTCDateTime)
    priority: Mapped[str] = mapped_column(String(16), default="medium")
    budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(20), default="scheduled", index=True)
    recurrence: Mapped[dict | None] = mapped_column(JSON)  # {freq:'weekly', by_weekday:[0..6], until:'YYYY-MM-DD'}
    parent_event_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("events.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    reminder_sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # ~24h reminder
    reminder_hour_sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # ~1h reminder

    branch = relationship("Branch", lazy="joined")
    department = relationship("Department", lazy="joined")
    studio = relationship("Studio", lazy="joined")
    assignments = relationship("EventAssignment", cascade="all, delete-orphan", lazy="selectin")
    milestones = relationship("EventMilestone", cascade="all, delete-orphan", lazy="selectin")


class EventAssignment(Base, OrgMixin, TimestampMixin):
    __tablename__ = "event_assignments"
    __table_args__ = (UniqueConstraint("event_id", "profile_id", name="uq_event_assignment"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("events.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(60), default="performer")

    profile = relationship("Profile", lazy="joined")


class EventMilestone(Base, OrgMixin, TimestampMixin):
    __tablename__ = "event_milestones"
    id: Mapped[uuid.UUID] = uuid_pk()
    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("events.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    due_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(String(20), default="pending")


class StudioBooking(Base, OrgMixin, TimestampMixin):
    __tablename__ = "studio_bookings"
    __table_args__ = (Index("ix_studio_bookings_studio_time", "studio_id", "start_at", "end_at"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    studio_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("studios.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="CASCADE"), index=True)
    event_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("events.id", ondelete="CASCADE"), index=True)
    batch_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("student_batches.id", ondelete="CASCADE"))
    booked_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200))
    booking_type: Mapped[str] = mapped_column(String(20), default="reservation")  # reservation|event|class|maintenance
    start_at: Mapped[datetime] = mapped_column(UTCDateTime)
    end_at: Mapped[datetime] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(String(20), default="confirmed")  # confirmed|cancelled
    notes: Mapped[str | None] = mapped_column(Text)

    studio = relationship("Studio", lazy="joined")
