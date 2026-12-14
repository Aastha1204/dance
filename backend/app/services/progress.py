from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.models import Project, Task


def recompute_project_progress(db: Session, project_id) -> float:
    """Project progress = weighted mean of *approved* task progress (task.weight x task.approved_pct)."""
    if not project_id:
        return 0.0
    project = db.get(Project, project_id)
    if not project:
        return 0.0
    tasks = db.scalars(select(Task).where(Task.project_id == project_id, Task.deleted_at.is_(None))).all()
    total_weight = sum(max(t.weight, 1) for t in tasks)
    progress = round(sum(max(t.weight, 1) * t.approved_pct for t in tasks) / total_weight, 1) if total_weight else 0.0
    project.progress = progress
    if progress >= 100 and project.status == "active":
        project.status = "completed"
    return progress


def add_task_history(task: Task, actor_name: str | None, action: str, detail: str | None = None) -> None:
    entry = {"at": utcnow().isoformat(), "by": actor_name, "action": action, "detail": detail}
    task.history = [*(task.history or []), entry][-100:]
