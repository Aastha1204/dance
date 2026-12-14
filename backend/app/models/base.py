import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Uuid
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.core.db import UTCDateTime, utcnow


class Role(StrEnum):
    OWNER = "owner"
    BRANCH_MANAGER = "branch_manager"
    DEPARTMENT_HEAD = "department_head"
    EMPLOYEE = "employee"
    RECEPTIONIST = "receptionist"


class TaskStatus(StrEnum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    OVERDUE = "overdue"


OPEN_TASK_STATUSES = [s.value for s in TaskStatus if s != TaskStatus.APPROVED]


class Priority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EventCategory(StrEnum):
    WEDDING = "wedding"
    WEDDING_REHEARSAL = "wedding_rehearsal"
    DANCE_SHOOT = "dance_shoot"
    MOVIE_CHOREOGRAPHY = "movie_choreography"
    DANCE_CLASS = "dance_class"
    STUDIO_BOOKING = "studio_booking"
    CORPORATE_EVENT = "corporate_event"
    LIVE_PERFORMANCE = "live_performance"
    CUSTOM = "custom"


class EventStatus(StrEnum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class ProjectCategory(StrEnum):
    WEDDING = "wedding"
    DANCE_SHOOT = "dance_shoot"
    MOVIE = "movie"
    DANCE_CLASSES = "dance_classes"
    CORPORATE_EVENT = "corporate_event"
    CUSTOM = "custom"


class ProjectStatus(StrEnum):
    PLANNING = "planning"
    ACTIVE = "active"
    ON_HOLD = "on_hold"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SubmissionStatus(StrEnum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class AttendanceStatus(StrEnum):
    PRESENT = "present"
    LATE = "late"
    ABSENT = "absent"


class DeliveryStatus(StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    SIMULATED = "simulated"  # never delivered to a real device
    SKIPPED = "skipped"
    HANDED_OFF = "handed_off"  # user opened the message in their own WhatsApp; delivery is NOT confirmed


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow, nullable=False)


class SoftDeleteMixin:
    deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True, index=True)


class OrgMixin:
    @declared_attr
    def organization_id(cls) -> Mapped[uuid.UUID]:
        return mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
