from collections.abc import Callable

import jwt
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import apply_rls_context, get_db
from app.core.permissions import Principal, build_principal
from app.core.security import decode_token
from app.models import Profile, Role


def _extract_token(request: Request) -> str | None:
    auth = request.headers.get("authorization")
    if auth and auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get("df_token")


def get_principal(
    request: Request,
    db: Session = Depends(get_db),
    x_branch_id: str | None = Header(default=None),
) -> Principal:
    token = _extract_token(request)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        claims = decode_token(token)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    profile = db.scalar(select(Profile).where(Profile.auth_user_id == claims["sub"], Profile.deleted_at.is_(None)))
    if not profile or not profile.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or disabled")
    principal = build_principal(db, profile, x_branch_id)
    apply_rls_context(db, profile.auth_user_id, profile.organization_id, profile.role)
    request.state.principal = principal
    return principal


def require_roles(*roles: Role) -> Callable[..., Principal]:
    allowed = set(roles)

    def dep(principal: Principal = Depends(get_principal)) -> Principal:
        if principal.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {', '.join(sorted(r.value for r in allowed))}")
        return principal

    return dep


MANAGER_ROLES = (Role.OWNER, Role.BRANCH_MANAGER, Role.DEPARTMENT_HEAD)
FRONT_DESK_ROLES = (Role.OWNER, Role.BRANCH_MANAGER, Role.RECEPTIONIST)
