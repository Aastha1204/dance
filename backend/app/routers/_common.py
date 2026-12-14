import uuid
from typing import Any

from fastapi import HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session


class PageParams:
    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)):
        self.page = page
        self.page_size = page_size


def paginate(db: Session, q, params: PageParams, ser) -> dict[str, Any]:
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    rows = db.scalars(q.limit(params.page_size).offset((params.page - 1) * params.page_size)).unique().all()
    return {"items": [ser(r) for r in rows], "total": total, "page": params.page, "page_size": params.page_size}


def get_or_404(db: Session, model, id_: uuid.UUID, org_id: uuid.UUID, label: str = "Item"):
    obj = db.get(model, id_)
    if obj is None or getattr(obj, "organization_id", org_id) != org_id or getattr(obj, "deleted_at", None) is not None:
        raise HTTPException(404, f"{label} not found")
    return obj


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None
