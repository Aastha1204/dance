"""Request bodies (validated with Pydantic)."""
import uuid
from datetime import date, datetime, time
from datetime import date as DateT
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

RoleT = Literal["owner", "branch_manager", "department_head", "employee", "receptionist"]
PriorityT = Literal["low", "medium", "high", "critical"]
TaskStatusT = Literal["not_started", "in_progress", "submitted", "under_review", "approved", "rejected", "overdue"]
EventCategoryT = Literal["wedding", "wedding_rehearsal", "dance_shoot", "movie_choreography", "dance_class", "studio_booking",
                         "corporate_event", "live_performance", "custom"]
EventStatusT = Literal["scheduled", "confirmed", "in_progress", "completed", "cancelled"]
ProjectCategoryT = Literal["wedding", "dance_shoot", "movie", "dance_classes", "corporate_event", "custom"]
ProjectStatusT = Literal["planning", "active", "on_hold", "completed", "cancelled"]
DeptCategoryT = Literal["wedding_choreography", "dance_shoots", "movie_entertainment", "dance_classes", "studio_management",
                        "corporate_events", "live_performances", "custom_projects"]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(In):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class ChangePasswordIn(In):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class BranchIn(In):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=20)
    city: str | None = None
    address: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    manager_id: uuid.UUID | None = None
    status: Literal["active", "inactive"] = "active"


class BranchPatch(In):
    name: str | None = Field(None, min_length=2, max_length=120)
    city: str | None = None
    address: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    manager_id: uuid.UUID | None = None
    status: Literal["active", "inactive"] | None = None


class DepartmentIn(In):
    branch_id: uuid.UUID
    name: str = Field(min_length=2, max_length=120)
    category: DeptCategoryT
    description: str | None = None
    head_id: uuid.UUID | None = None


class DepartmentPatch(In):
    name: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = None
    head_id: uuid.UUID | None = None


class EmployeeIn(In):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str | None = Field(None, max_length=32)
    role: RoleT
    job_title: str | None = None
    primary_branch_id: uuid.UUID
    department_id: uuid.UUID | None = None
    extra_branch_ids: list[uuid.UUID] = []
    whatsapp_opt_in: bool = False
    password: str | None = Field(None, min_length=10, max_length=200, description="Local auth only")
    skills: list[str] = []


class EmployeePatch(In):
    full_name: str | None = None
    phone: str | None = None
    job_title: str | None = None
    department_id: uuid.UUID | None = None
    is_active: bool | None = None
    whatsapp_opt_in: bool | None = None
    skills: list[str] | None = None


class ClientIn(In):
    name: str = Field(min_length=2, max_length=200)
    company: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    notes: str | None = None


class RecurrenceIn(In):
    freq: Literal["weekly"] = "weekly"
    by_weekday: list[int] = Field(default_factory=list, description="0=Mon..6=Sun")
    until: date | None = None
    count: int | None = Field(None, ge=1, le=104)

    @model_validator(mode="after")
    def _end(self):
        if not self.until and not self.count:
            raise ValueError("Provide 'until' or 'count'")
        return self


class EventIn(In):
    title: str = Field(min_length=2, max_length=200)
    category: EventCategoryT
    branch_id: uuid.UUID
    department_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    studio_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    client_name: str | None = None
    description: str | None = None
    venue: str | None = None
    start_at: datetime
    end_at: datetime
    deadline: datetime | None = None
    priority: PriorityT = "medium"
    budget: Decimal | None = Field(None, ge=0)
    status: EventStatusT = "scheduled"
    assignee_ids: list[uuid.UUID] = []
    recurrence: RecurrenceIn | None = None
    allow_employee_conflicts: bool = False

    @model_validator(mode="after")
    def _times(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class EventPatch(In):
    title: str | None = None
    category: EventCategoryT | None = None
    department_id: uuid.UUID | None = None
    studio_id: uuid.UUID | None = None
    client_name: str | None = None
    description: str | None = None
    venue: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    deadline: datetime | None = None
    priority: PriorityT | None = None
    budget: Decimal | None = None
    status: EventStatusT | None = None
    assignee_ids: list[uuid.UUID] | None = None
    allow_employee_conflicts: bool = False
    apply_to_series: bool = False


class ConflictCheckIn(In):
    start_at: datetime
    end_at: datetime
    assignee_ids: list[uuid.UUID] = []
    studio_id: uuid.UUID | None = None
    exclude_event_id: uuid.UUID | None = None
    recurrence: RecurrenceIn | None = None


class MilestoneIn(In):
    title: str = Field(min_length=2, max_length=200)
    due_date: date | None = None
    status: Literal["pending", "done"] = "pending"


class ProjectIn(In):
    title: str = Field(min_length=2, max_length=200)
    category: ProjectCategoryT
    description: str | None = None
    branch_id: uuid.UUID
    department_id: uuid.UUID | None = None
    client_id: uuid.UUID | None = None
    client: ClientIn | None = None
    manager_id: uuid.UUID | None = None
    member_ids: list[uuid.UUID] = []
    start_date: date | None = None
    end_date: date | None = None
    deadline: date | None = None
    budget: Decimal | None = Field(None, ge=0)
    status: ProjectStatusT = "active"
    milestones: list[MilestoneIn] = []


class ProjectPatch(In):
    title: str | None = None
    category: ProjectCategoryT | None = None
    description: str | None = None
    department_id: uuid.UUID | None = None
    manager_id: uuid.UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    deadline: date | None = None
    budget: Decimal | None = None
    status: ProjectStatusT | None = None


class MemberIn(In):
    profile_id: uuid.UUID
    role: str = "member"


class TaskIn(In):
    title: str = Field(min_length=2, max_length=200)
    description: str | None = None
    project_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None
    extra_assignee_ids: list[uuid.UUID] = []
    manager_id: uuid.UUID | None = None
    priority: PriorityT = "medium"
    start_date: date | None = None
    deadline: datetime | None = None
    weight: int = Field(1, ge=1, le=10)


class TaskPatch(In):
    title: str | None = None
    description: str | None = None
    assignee_id: uuid.UUID | None = None
    manager_id: uuid.UUID | None = None
    priority: PriorityT | None = None
    status: TaskStatusT | None = None
    start_date: date | None = None
    deadline: datetime | None = None
    weight: int | None = Field(None, ge=1, le=10)
    completion_pct: int | None = Field(None, ge=0, le=100)


class CommentIn(In):
    body: str = Field(min_length=1, max_length=4000)


class SubmissionIn(In):
    task_id: uuid.UUID
    work_done: str = Field(min_length=3, max_length=5000)
    completion_pct: int = Field(ge=0, le=100)
    pending_activities: str | None = Field(None, max_length=3000)
    blockers: str | None = Field(None, max_length=3000)
    work_date: date | None = None


class ReviewIn(In):
    decision: Literal["approve", "reject"]
    note: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _note(self):
        if self.decision == "reject" and not self.note:
            raise ValueError("A note is required when rejecting")
        return self


class UploadRequestIn(In):
    file_name: str = Field(min_length=1, max_length=300)
    mime_type: str
    size_bytes: int = Field(gt=0)
    task_id: uuid.UUID | None = None
    submission_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    event_id: uuid.UUID | None = None


class StudentIn(In):
    full_name: str = Field(min_length=2, max_length=160)
    phone: str | None = Field(None, max_length=32)
    email: EmailStr | None = None
    date_of_birth: date | None = None
    parent_name: str | None = None
    parent_phone: str | None = None
    branch_id: uuid.UUID
    batch_ids: list[uuid.UUID] = []
    membership_plan: str | None = None
    membership_months: int | None = Field(None, ge=1, le=24)
    fee_amount: Decimal | None = Field(None, ge=0)
    payment_status: Literal["paid", "pending"] | None = None
    payment_method: Literal["cash", "upi", "card", "bank"] | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _minor(self):
        if self.date_of_birth:
            today = date.today()
            age = today.year - self.date_of_birth.year - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))
            if age < 18 and not self.parent_phone:
                raise ValueError("Parent contact is required for students under 18")
        if not self.phone and not self.parent_phone:
            raise ValueError("Provide a phone number or a parent phone number")
        return self


class StudentPatch(In):
    full_name: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    date_of_birth: date | None = None
    parent_name: str | None = None
    parent_phone: str | None = None
    status: Literal["active", "inactive"] | None = None
    notes: str | None = None


class EnrollIn(In):
    batch_id: uuid.UUID


class MembershipIn(In):
    plan_name: str = Field(min_length=2, max_length=120)
    start_date: date
    end_date: date
    fee_amount: Decimal = Field(ge=0)

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on/after start_date")
        return self


class PaymentIn(In):
    amount: Decimal = Field(gt=0)
    branch_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    membership_id: uuid.UUID | None = None
    direction: Literal["income", "expense"] = "income"
    category: str = "membership_fee"
    paid_on: date | None = None
    due_on: date | None = None
    method: Literal["cash", "upi", "card", "bank"] | None = None
    status: Literal["paid", "pending", "overdue"] = "paid"
    reference: str | None = None


class BatchIn(In):
    branch_id: uuid.UUID
    name: str = Field(min_length=2, max_length=120)
    dance_style: str = Field(min_length=2, max_length=80)
    level: str | None = None
    instructor_id: uuid.UUID | None = None
    studio_id: uuid.UUID | None = None
    class_days: list[int] = Field(min_length=1)
    start_time: time
    end_time: time
    capacity: int = Field(25, ge=1, le=500)
    grace_minutes: int | None = Field(None, ge=0, le=240)

    @field_validator("class_days")
    @classmethod
    def _days(cls, v):
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("class_days must be 0 (Mon) .. 6 (Sun)")
        return sorted(set(v))

    @model_validator(mode="after")
    def _t(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class BatchPatch(In):
    name: str | None = None
    dance_style: str | None = None
    level: str | None = None
    instructor_id: uuid.UUID | None = None
    studio_id: uuid.UUID | None = None
    class_days: list[int] | None = None
    start_time: time | None = None
    end_time: time | None = None
    capacity: int | None = Field(None, ge=1, le=500)
    grace_minutes: int | None = Field(None, ge=0, le=240)
    is_active: bool | None = None


class CheckInIn(In):
    qr_token: str = Field(min_length=6, max_length=64)
    batch_id: uuid.UUID | None = None


class MarkIn(In):
    batch_id: uuid.UUID
    student_id: uuid.UUID
    session_date: date
    status: Literal["present", "late", "absent"]
    reason: str | None = Field(None, max_length=500)


class BulkMarkIn(In):
    batch_id: uuid.UUID
    session_date: date
    marks: list[dict] = Field(description="[{student_id, status}]")
    reason: str | None = None


class StudioIn(In):
    branch_id: uuid.UUID
    name: str = Field(min_length=2, max_length=120)
    capacity: int = Field(20, ge=1, le=2000)
    area_sqft: float | None = None
    hourly_rate: Decimal | None = None
    status: Literal["available", "maintenance", "inactive"] = "available"
    equipment: list[dict] = []


class StudioPatch(In):
    name: str | None = None
    capacity: int | None = None
    area_sqft: float | None = None
    hourly_rate: Decimal | None = None
    status: Literal["available", "maintenance", "inactive"] | None = None
    equipment: list[dict] | None = None


class BookingIn(In):
    title: str = Field(min_length=2, max_length=200)
    start_at: datetime
    end_at: datetime
    booking_type: Literal["reservation", "maintenance"] = "reservation"
    notes: str | None = None

    @model_validator(mode="after")
    def _t(self):
        if self.end_at <= self.start_at:
            raise ValueError("end_at must be after start_at")
        return self


class MaintenanceIn(In):
    note: str = Field(min_length=2, max_length=1000)
    date: DateT | None = None


class PreferenceIn(In):
    event_type: str
    in_app: bool = True
    whatsapp: bool = False
    email: bool = False


class AskIn(In):
    question: str = Field(min_length=2, max_length=2000)
    history: list[dict] = Field(default_factory=list, max_length=20)


class ConfirmIn(In):
    interaction_id: uuid.UUID
    action_id: str


class OrgPatch(In):
    name: str | None = None
    timezone: str | None = None


class RulePatch(In):
    enabled: bool | None = None
    config: dict | None = None


class WhatsAppTestIn(In):
    to_profile_id: uuid.UUID | None = None
    message: str = Field(min_length=1, max_length=1000)
