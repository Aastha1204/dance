"""Central authorisation: who is calling, and which rows they may see or change.

Every router builds queries through these helpers, so the API layer enforces the same rules
as the PostgreSQL RLS policies in supabase/rls.sql.
"""
import uuid
from dataclasses import dataclass, field

from fastapi import HTTPException, status
from sqlalchemy import false, or_, select, true
from sqlalchemy.orm import Session

from app.models import (
    Branch,
    Event,
    EventAssignment,
    Profile,
    Project,
    ProjectMember,
    Role,
    Student,
    StudentBatch,
    Task,
    TaskAssignment,
    TaskSubmission,
    UserBranchRole,
)

MANAGERS = {Role.OWNER, Role.BRANCH_MANAGER, Role.DEPARTMENT_HEAD}


@dataclass
class Principal:
    profile: Profile
    role: Role
    org_id: uuid.UUID
    branch_ids: set[uuid.UUID] = field(default_factory=set)
    department_ids: set[uuid.UUID] = field(default_factory=set)
    selected_branch_id: uuid.UUID | None = None

    @property
    def id(self) -> uuid.UUID:
        return self.profile.id

    @property
    def is_owner(self) -> bool:
        return self.role == Role.OWNER

    # ---------- branch helpers ----------
    def effective_branch_ids(self) -> set[uuid.UUID] | None:
        """None means 'all branches of the org' (owner without a branch selected)."""
        if self.selected_branch_id:
            if self.selected_branch_id not in self.branch_ids:
                raise HTTPException(status.HTTP_403_FORBIDDEN, "No access to the selected branch")
            return {self.selected_branch_id}
        return None if self.is_owner else set(self.branch_ids)

    def branch_clause(self, column):
        ids = self.effective_branch_ids()
        if ids is None:
            return true()
        return column.in_(ids) if ids else false()

    def can_access_branch(self, branch_id: uuid.UUID | None) -> bool:
        # Owners see every branch *of their own organisation* (branch_ids is pre-filled with them).
        return branch_id is not None and branch_id in self.branch_ids

    def ensure_branch(self, branch_id: uuid.UUID | None) -> None:
        if not self.can_access_branch(branch_id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this branch")

    def can_manage(self, branch_id: uuid.UUID | None, department_id: uuid.UUID | None = None) -> bool:
        """Create/update rights for work items (projects, tasks, events)."""
        if self.is_owner:
            return branch_id is None or branch_id in self.branch_ids
        if self.role == Role.BRANCH_MANAGER:
            return branch_id in self.branch_ids
        if self.role == Role.DEPARTMENT_HEAD:
            return department_id is not None and department_id in self.department_ids
        return False

    def ensure_manage(self, branch_id, department_id=None) -> None:
        if not self.can_manage(branch_id, department_id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not allowed to manage items in this branch/department")

    def can_front_desk(self, branch_id: uuid.UUID | None) -> bool:
        if self.is_owner:
            return branch_id in self.branch_ids
        return self.role in (Role.BRANCH_MANAGER, Role.RECEPTIONIST) and branch_id in self.branch_ids

    def ensure_front_desk(self, branch_id) -> None:
        if not self.can_front_desk(branch_id):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Front-desk permission required for this branch")

    # ---------- row scopes ----------
    def tasks_clause(self):
        base = [Task.organization_id == self.org_id, Task.deleted_at.is_(None), self.branch_clause(Task.branch_id)]
        if self.role in (Role.OWNER, Role.BRANCH_MANAGER):
            return base
        if self.role == Role.DEPARTMENT_HEAD:
            return base + [or_(Task.department_id.in_(self.department_ids or {uuid.uuid4()}), Task.manager_id == self.id)]
        if self.role == Role.EMPLOYEE:
            assigned = select(TaskAssignment.task_id).where(TaskAssignment.profile_id == self.id)
            return base + [or_(Task.assignee_id == self.id, Task.id.in_(assigned))]
        return base + [false()]

    def projects_clause(self):
        base = [Project.organization_id == self.org_id, Project.deleted_at.is_(None), self.branch_clause(Project.branch_id)]
        if self.role in (Role.OWNER, Role.BRANCH_MANAGER):
            return base
        if self.role == Role.DEPARTMENT_HEAD:
            return base + [or_(Project.department_id.in_(self.department_ids or {uuid.uuid4()}), Project.manager_id == self.id)]
        if self.role == Role.EMPLOYEE:
            member = select(ProjectMember.project_id).where(ProjectMember.profile_id == self.id)
            return base + [or_(Project.id.in_(member), Project.manager_id == self.id)]
        return base + [false()]

    def events_clause(self):
        base = [Event.organization_id == self.org_id, Event.deleted_at.is_(None), self.branch_clause(Event.branch_id)]
        if self.role in (Role.OWNER, Role.BRANCH_MANAGER, Role.RECEPTIONIST):
            return base
        assigned = select(EventAssignment.event_id).where(EventAssignment.profile_id == self.id)
        if self.role == Role.DEPARTMENT_HEAD:
            return base + [or_(Event.department_id.in_(self.department_ids or {uuid.uuid4()}), Event.id.in_(assigned))]
        return base + [Event.id.in_(assigned)]

    def submissions_clause(self):
        base = [TaskSubmission.organization_id == self.org_id, self.branch_clause(TaskSubmission.branch_id)]
        if self.role in (Role.OWNER, Role.BRANCH_MANAGER):
            return base
        if self.role == Role.DEPARTMENT_HEAD:
            return base + [TaskSubmission.department_id.in_(self.department_ids or {uuid.uuid4()})]
        if self.role == Role.EMPLOYEE:
            return base + [TaskSubmission.submitted_by == self.id]
        return base + [false()]

    def students_clause(self):
        base = [Student.organization_id == self.org_id, Student.deleted_at.is_(None), self.branch_clause(Student.branch_id)]
        if self.role in (Role.OWNER, Role.BRANCH_MANAGER, Role.RECEPTIONIST):
            return base
        return base + [false()]

    def batches_clause(self):
        base = [StudentBatch.organization_id == self.org_id, StudentBatch.deleted_at.is_(None), self.branch_clause(StudentBatch.branch_id)]
        if self.role in (Role.OWNER, Role.BRANCH_MANAGER, Role.RECEPTIONIST):
            return base
        return base + [StudentBatch.instructor_id == self.id]

    def profiles_clause(self):
        base = [Profile.organization_id == self.org_id, Profile.deleted_at.is_(None)]
        if self.role == Role.OWNER:
            ids = self.effective_branch_ids()
            if ids is None:
                return base
            in_branch = select(UserBranchRole.profile_id).where(UserBranchRole.branch_id.in_(ids))
            return base + [or_(Profile.primary_branch_id.in_(ids), Profile.id.in_(in_branch))]
        ids = self.effective_branch_ids() or set()
        in_branch = select(UserBranchRole.profile_id).where(UserBranchRole.branch_id.in_(ids))
        if self.role in (Role.BRANCH_MANAGER, Role.RECEPTIONIST):
            return base + [or_(Profile.primary_branch_id.in_(ids), Profile.id.in_(in_branch))]
        if self.role == Role.DEPARTMENT_HEAD:
            return base + [or_(Profile.department_id.in_(self.department_ids or {uuid.uuid4()}), Profile.id == self.id)]
        return base + [Profile.id == self.id]

    def ensure_task_visible(self, db: Session, task: Task | None) -> Task:
        if task is None or task.organization_id != self.org_id or task.deleted_at is not None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
        ok = db.scalar(select(Task.id).where(Task.id == task.id, *self.tasks_clause()))
        if not ok:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
        return task

    def can_review(self, submission: TaskSubmission) -> bool:
        if submission.submitted_by == self.id:
            return False  # nobody approves their own work
        return self.can_manage(submission.branch_id, submission.department_id)


def build_principal(db: Session, profile: Profile, selected_branch: str | None) -> Principal:
    role = Role(profile.role)
    rows = db.execute(
        select(UserBranchRole.branch_id, UserBranchRole.department_id).where(UserBranchRole.profile_id == profile.id)
    ).all()
    branch_ids = {r.branch_id for r in rows}
    department_ids = {r.department_id for r in rows if r.department_id}
    if profile.primary_branch_id:
        branch_ids.add(profile.primary_branch_id)
    if profile.department_id and role == Role.DEPARTMENT_HEAD:
        department_ids.add(profile.department_id)
    if role == Role.OWNER:
        branch_ids = set(
            db.scalars(select(Branch.id).where(Branch.organization_id == profile.organization_id, Branch.deleted_at.is_(None)))
        )
    sel = None
    if selected_branch and selected_branch not in ("all", ""):
        try:
            sel = uuid.UUID(selected_branch)
        except ValueError:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid X-Branch-Id header")
    return Principal(profile=profile, role=role, org_id=profile.organization_id, branch_ids=branch_ids,
                     department_ids=department_ids, selected_branch_id=sel)
