import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, BigInteger, Date, Float, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, UTCDateTime
from app.models.base import OrgMixin, SoftDeleteMixin, TimestampMixin, uuid_pk


class Project(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "projects"
    __table_args__ = (Index("ix_projects_branch_status", "branch_id", "status"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40))
    description: Mapped[str | None] = mapped_column(Text)
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="RESTRICT"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("departments.id", ondelete="SET NULL"), index=True)
    client_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("clients.id", ondelete="SET NULL"))
    manager_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    deadline: Mapped[date | None] = mapped_column(Date, index=True)
    budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(20), default="planning", index=True)
    progress: Mapped[float] = mapped_column(Float, default=0.0)

    client = relationship("Client", lazy="joined")
    manager = relationship("Profile", foreign_keys=[manager_id], lazy="joined")
    branch = relationship("Branch", lazy="joined")
    department = relationship("Department", lazy="joined")
    members = relationship("ProjectMember", cascade="all, delete-orphan", back_populates="project")
    milestones = relationship("ProjectMilestone", cascade="all, delete-orphan", order_by="ProjectMilestone.due_date")


class ProjectMember(Base, OrgMixin, TimestampMixin):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "profile_id", name="uq_project_member"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(60), default="member")

    project = relationship("Project", back_populates="members")
    profile = relationship("Profile", lazy="joined")


class ProjectMilestone(Base, OrgMixin, TimestampMixin):
    __tablename__ = "project_milestones"
    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|done
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class Task(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_assignee_status", "assignee_id", "status"),
        Index("ix_tasks_branch_status", "branch_id", "status"),
    )
    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="RESTRICT"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("departments.id", ondelete="SET NULL"), index=True)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    manager_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    priority: Mapped[str] = mapped_column(String(16), default="medium")
    status: Mapped[str] = mapped_column(String(20), default="not_started", index=True)
    start_date: Mapped[date | None] = mapped_column(Date)
    deadline: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    completion_pct: Mapped[int] = mapped_column(Integer, default=0)  # latest reported by employee
    approved_pct: Mapped[int] = mapped_column(Integer, default=0)  # latest approved by reviewer
    weight: Mapped[int] = mapped_column(Integer, default=1)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    history: Mapped[list] = mapped_column(JSON, default=list)

    assignee = relationship("Profile", foreign_keys=[assignee_id], lazy="joined")
    manager = relationship("Profile", foreign_keys=[manager_id], lazy="joined")
    project = relationship("Project", lazy="joined")
    branch = relationship("Branch", lazy="joined")
    department = relationship("Department", lazy="joined")


class TaskAssignment(Base, OrgMixin, TimestampMixin):
    __tablename__ = "task_assignments"
    __table_args__ = (UniqueConstraint("task_id", "profile_id", name="uq_task_assignment"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    task_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    profile_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))


class TaskComment(Base, OrgMixin, TimestampMixin):
    __tablename__ = "task_comments"
    id: Mapped[uuid.UUID] = uuid_pk()
    task_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text)

    author = relationship("Profile", lazy="joined")


class TaskSubmission(Base, OrgMixin, TimestampMixin):
    __tablename__ = "task_submissions"
    __table_args__ = (Index("ix_submissions_status", "organization_id", "status"),)
    id: Mapped[uuid.UUID] = uuid_pk()
    task_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="SET NULL"), index=True)
    branch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("branches.id", ondelete="RESTRICT"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("departments.id", ondelete="SET NULL"), index=True)
    submitted_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    work_date: Mapped[date] = mapped_column(Date, index=True)
    work_done: Mapped[str] = mapped_column(Text)
    completion_pct: Mapped[int] = mapped_column(Integer)
    pending_activities: Mapped[str | None] = mapped_column(Text)
    blockers: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="submitted", index=True)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"))
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    task = relationship("Task", lazy="joined")
    submitter = relationship("Profile", foreign_keys=[submitted_by], lazy="joined")
    reviewer = relationship("Profile", foreign_keys=[reviewer_id], lazy="joined")
    media = relationship("MediaFile", lazy="selectin", primaryjoin="MediaFile.submission_id==TaskSubmission.id", viewonly=True)


class MediaFile(Base, OrgMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "media_files"
    id: Mapped[uuid.UUID] = uuid_pk()
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), index=True)
    bucket: Mapped[str] = mapped_column(String(100))
    storage_path: Mapped[str] = mapped_column(String(500), unique=True)
    storage_backend: Mapped[str] = mapped_column(String(20), default="local")  # local|supabase
    file_name: Mapped[str] = mapped_column(String(300))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(String(20))  # video|image|document
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|uploaded
    uploaded_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("projects.id", ondelete="SET NULL"), index=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("tasks.id", ondelete="SET NULL"), index=True)
    submission_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("task_submissions.id", ondelete="SET NULL"), index=True)
    event_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("events.id", ondelete="SET NULL"), index=True)
