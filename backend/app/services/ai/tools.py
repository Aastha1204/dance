"""Typed, permission-aware tools for the AI Operations Assistant.

Each tool validates its arguments with Pydantic, runs with the caller's Principal (so it can only
see what the caller may see) and returns plain JSON built from database rows.
"""
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from datetime import date as DateT
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Principal
from app.models import Branch, Task
from app.services import analytics
from app.services.notifications import notify


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class BranchPerfArgs(_Args):
    days: int = Field(30, ge=1, le=365, description="Attendance look-back window in days")


class DayArgs(_Args):
    date: DateT | None = Field(None, description="ISO date (YYYY-MM-DD). Defaults to today in the organisation timezone.")


class PendingTasksArgs(_Args):
    branch_name: str | None = Field(None, description="Optional branch name, e.g. 'Thane'")
    limit: int = Field(20, ge=1, le=100)


class LimitArgs(_Args):
    limit: int = Field(20, ge=1, le=100)


class AttendanceArgs(_Args):
    start_date: date | None = Field(None, description="Start date (inclusive). Defaults to today.")
    end_date: date | None = Field(None, description="End date (inclusive). Defaults to start_date.")
    branch_name: str | None = None


class DeadlineArgs(_Args):
    days: int = Field(7, ge=1, le=90, description="Look-ahead window in days")


class ProjectArgs(_Args):
    category: Literal["wedding", "dance_shoot", "movie", "dance_classes", "corporate_event", "custom"] | None = None
    delayed_only: bool = False


class ApprovalArgs(_Args):
    video_only: bool = False


class AbsentArgs(_Args):
    date: DateT | None = None
    batch: str | None = Field(None, description="Part of a batch name to filter on")
    part_of_day: Literal["morning", "afternoon", "evening"] | None = None


class MembershipArgs(_Args):
    days: int = Field(14, ge=1, le=90)


class LowAttendanceArgs(_Args):
    days: int = Field(30, ge=7, le=180)
    threshold_pct: float = Field(60, ge=1, le=100)


class ReminderArgs(_Args):
    task_id: uuid.UUID = Field(description="ID of the task to remind the assignee about")
    message: str | None = Field(None, max_length=300)


def _branch_id(db: Session, p: Principal, name: str | None):
    if not name:
        return None
    b = db.scalar(select(Branch).where(Branch.organization_id == p.org_id, func.lower(Branch.name) == name.strip().lower(),
                                       Branch.deleted_at.is_(None)))
    if not b:
        b = db.scalar(select(Branch).where(Branch.organization_id == p.org_id, Branch.name.ilike(f"%{name.strip()}%")))
    if not b or not p.can_access_branch(b.id):
        raise ValueError(f"Branch '{name}' not found or not accessible")
    return b.id


def t_branch_performance(db, p, a: BranchPerfArgs):
    return {"branches": analytics.branch_performance(db, p, a.days)}


def t_today_events(db, p, a: DayArgs):
    ev = analytics.today_events(db, p, a.date)
    return {"date": (a.date.isoformat() if a.date else "today"), "count": len(ev), "events": ev}


def t_pending_tasks(db, p, a: PendingTasksArgs):
    return analytics.pending_tasks(db, p, _branch_id(db, p, a.branch_name), a.limit)


def t_overdue_tasks(db, p, a: LimitArgs):
    return analytics.overdue_tasks(db, p, a.limit)


def t_employee_submissions(db, p, a: DayArgs):
    return analytics.employee_submissions(db, p, a.date)


def t_attendance_summary(db, p, a: AttendanceArgs):
    end = a.end_date or a.start_date
    return analytics.attendance_summary(db, p, a.start_date, end, branch_id=_branch_id(db, p, a.branch_name))


def t_upcoming_deadlines(db, p, a: DeadlineArgs):
    return analytics.upcoming_deadlines(db, p, a.days)


def t_project_progress(db, p, a: ProjectArgs):
    rows = analytics.project_progress(db, p, a.category, a.delayed_only)
    return {"count": len(rows), "projects": rows}


def t_pending_approvals(db, p, a: ApprovalArgs):
    return analytics.pending_approvals(db, p, a.video_only)


def t_absent_students(db, p, a: AbsentArgs):
    return analytics.absent_students(db, p, a.date, a.batch, a.part_of_day)


def t_expiring_memberships(db, p, a: MembershipArgs):
    return analytics.expiring_memberships(db, p, a.days)


def t_low_attendance(db, p, a: LowAttendanceArgs):
    return analytics.low_attendance_students(db, p, a.days, a.threshold_pct)


def t_send_task_reminder(db, p, a: ReminderArgs):
    task = p.ensure_task_visible(db, db.get(Task, a.task_id))
    if not p.can_manage(task.branch_id, task.department_id):
        raise HTTPException(403, "Only managers can send reminders")
    if not task.assignee_id:
        return {"sent": False, "reason": "Task has no assignee"}
    notify(db, org_id=p.org_id, event_type="ai_reminder", recipients=[task.assignee_id], title=f"Reminder: {task.title}",
           body=a.message or f"{p.profile.full_name} asked for an update on this task.", idem=f"ai-reminder:{task.id}:{uuid.uuid4()}",
           link=f"/tasks/{task.id}", entity_type="task", entity_id=task.id, branch_id=task.branch_id)
    return {"sent": True, "task": task.title, "to": task.assignee.full_name if task.assignee else None}


@dataclass
class Tool:
    name: str
    description: str
    args: type[_Args]
    fn: Callable
    sensitive: bool = False

    def schema(self) -> dict:
        s = self.args.model_json_schema()
        s.pop("title", None)
        return {"name": self.name, "description": self.description, "input_schema": s}


TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("get_branch_performance", "Per-branch employees, active projects, pending/completed/overdue tasks, attendance % and status.",
         BranchPerfArgs, t_branch_performance),
    Tool("get_today_events", "Events scheduled on a date (default today) across the branches the user can access.", DayArgs, t_today_events),
    Tool("get_pending_tasks", "Open tasks (not approved), with counts per branch. Optionally filter by branch name.", PendingTasksArgs, t_pending_tasks),
    Tool("get_overdue_tasks", "Open tasks whose deadline has passed, oldest first.", LimitArgs, t_overdue_tasks),
    Tool("get_employee_submissions", "Daily work submissions on a date, plus employees with open tasks who have NOT submitted that day.",
         DayArgs, t_employee_submissions),
    Tool("get_attendance_summary", "Student attendance totals (present/late/absent, %), daily series, per branch and per batch for a date range.",
         AttendanceArgs, t_attendance_summary),
    Tool("get_upcoming_deadlines", "Task and project deadlines within the next N days and critical projects (low progress, near deadline).",
         DeadlineArgs, t_upcoming_deadlines),
    Tool("get_project_progress", "Project progress (from approved deliverables), optionally by category or only delayed projects.",
         ProjectArgs, t_project_progress),
    Tool("get_pending_approvals", "Employee submissions awaiting review; set video_only for video proof submissions.", ApprovalArgs, t_pending_approvals),
    Tool("get_absent_students", "Students marked absent on a date, optionally filtered by batch name or part of day (morning/afternoon/evening).",
         AbsentArgs, t_absent_students),
    Tool("get_expiring_memberships", "Active memberships ending within N days.", MembershipArgs, t_expiring_memberships),
    Tool("get_low_attendance_students", "Students with attendance below a threshold over the last N days (min 3 sessions).",
         LowAttendanceArgs, t_low_attendance),
    Tool("send_task_reminder", "WRITE ACTION: send an in-app reminder to a task's assignee. Requires explicit user confirmation.",
         ReminderArgs, t_send_task_reminder, sensitive=True),
]}


def run_tool(db: Session, p: Principal, name: str, raw_args: dict) -> dict:
    tool = TOOLS.get(name)
    if not tool:
        return {"error": f"Unknown tool {name}"}
    try:
        args = tool.args.model_validate(raw_args or {})
    except Exception as exc:
        return {"error": f"Invalid arguments: {exc}"}
    try:
        return tool.fn(db, p, args)
    except (ValueError, HTTPException) as exc:
        return {"error": getattr(exc, "detail", None) or str(exc)}
