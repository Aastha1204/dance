import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.models import AuditLog


def _clean(v):
    if isinstance(v, (uuid.UUID, Decimal)):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [_clean(x) for x in v]
    return v


def snapshot(obj, fields: list[str]) -> dict:
    return {f: _clean(getattr(obj, f, None)) for f in fields}


def audit(db: Session, org_id, actor_id, action: str, entity_type: str, entity_id=None, *, branch_id=None,
          summary: str | None = None, before: dict | None = None, after: dict | None = None, ip: str | None = None) -> None:
    db.add(AuditLog(organization_id=org_id, actor_id=actor_id, action=action, entity_type=entity_type, entity_id=entity_id,
                    branch_id=branch_id, summary=summary, before=_clean(before), after=_clean(after), ip=ip, created_at=utcnow()))
