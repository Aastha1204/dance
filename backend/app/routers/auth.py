import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.deps import get_principal
from app.core.permissions import Principal
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Branch, Department, Organization, Profile
from app.schemas import ser
from app.schemas.inputs import ChangePasswordIn, LoginIn
from app.services.audit import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_cookie(resp: Response, token: str) -> None:
    resp.set_cookie("df_token", token, httponly=True, secure=settings.COOKIE_SECURE, samesite="lax",
                    max_age=settings.JWT_EXPIRE_MINUTES * 60, path="/")


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    profile = db.scalar(select(Profile).where(func.lower(Profile.email) == email, Profile.deleted_at.is_(None)))
    if settings.AUTH_PROVIDER == "supabase":
        if not (settings.SUPABASE_URL and settings.SUPABASE_ANON_KEY):
            raise HTTPException(500, "Supabase auth is not configured")
        r = httpx.post(f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=password",
                       headers={"apikey": settings.SUPABASE_ANON_KEY}, json={"email": email, "password": body.password}, timeout=15)
        if r.status_code != 200:
            raise HTTPException(401, "Invalid email or password")
        token = r.json()["access_token"]
        sub = r.json()["user"]["id"]
        if not profile or profile.auth_user_id != sub:
            raise HTTPException(403, "No Piyush Academy profile is linked to this account")
    else:
        if not profile or not verify_password(body.password, profile.password_hash):
            raise HTTPException(401, "Invalid email or password")
        token = create_access_token(profile.auth_user_id, {"org_id": str(profile.organization_id), "app_role": profile.role})
    if not profile.is_active:
        raise HTTPException(403, "Account disabled")
    profile.last_login_at = utcnow()
    audit(db, profile.organization_id, profile.id, "auth.login", "profile", profile.id, summary="Signed in",
          ip=request.client.host if request.client else None)
    db.commit()
    _set_cookie(response, token)
    return {"access_token": token, "token_type": "bearer", "user": ser.profile(profile)}


DEMO_ACCOUNTS = [("Piyush Sir", "owner"), ("Kunali Ma'am", "kunali"), ("Branch manager", "manager"), ("Department head", "head"),
                 ("Employee", "dancer"), ("Receptionist", "reception")]


def _one_click_allowed() -> bool:
    return settings.DEMO_ONE_CLICK_LOGIN and settings.APP_ENV == "demo" and settings.AUTH_PROVIDER == "local"


@router.get("/demo-accounts")
def demo_accounts():
    if not _one_click_allowed():
        return []
    return [{"label": label, "email": f"{user}@danceflow.demo"} for label, user in DEMO_ACCOUNTS]


class DemoLoginIn(BaseModel):
    email: str


@router.post("/demo-login")
def demo_login(body: DemoLoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """One-tap sign-in for the seeded demo accounts only. Disabled outside demo mode."""
    email = body.email.lower()
    if not _one_click_allowed() or email not in {f"{u}@danceflow.demo" for _, u in DEMO_ACCOUNTS}:
        raise HTTPException(404, "Not available")
    profile = db.scalar(select(Profile).where(func.lower(Profile.email) == email, Profile.deleted_at.is_(None)))
    if not profile or not profile.is_active:
        raise HTTPException(404, "Not available")
    token = create_access_token(profile.auth_user_id, {"org_id": str(profile.organization_id), "app_role": profile.role})
    profile.last_login_at = utcnow()
    audit(db, profile.organization_id, profile.id, "auth.demo_login", "profile", profile.id, summary="Signed in (demo one-tap)",
          ip=request.client.host if request.client else None)
    db.commit()
    _set_cookie(response, token)
    return {"ok": True}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("df_token", path="/")
    return {"ok": True}


@router.get("/me")
def me(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    org = db.get(Organization, p.org_id)
    branches = db.scalars(select(Branch).where(Branch.organization_id == p.org_id, Branch.deleted_at.is_(None),
                                               Branch.id.in_(p.branch_ids)).order_by(Branch.name)).all()
    depts = db.scalars(select(Department).where(Department.id.in_(p.department_ids))).all() if p.department_ids else []
    return {
        "user": ser.profile(p.profile),
        "role": p.role.value,
        "organization": {"id": str(org.id), "name": org.name, "timezone": org.timezone, "is_demo": org.is_demo},
        "branches": [{"id": str(b.id), "name": b.name, "code": b.code} for b in branches],
        "departments": [{"id": str(d.id), "name": d.name, "branch_id": str(d.branch_id)} for d in depts],
        "app_env": settings.APP_ENV,
        "integrations": {"whatsapp": "live" if settings.whatsapp_live else "simulator",
                         "ai": "claude" if settings.ANTHROPIC_API_KEY else "offline",
                         "storage": "supabase" if settings.supabase_storage else "local",
                         "auth": settings.AUTH_PROVIDER, "workers": "celery+redis" if settings.REDIS_URL else "inline"},
    }


@router.post("/change-password")
def change_password(body: ChangePasswordIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if settings.AUTH_PROVIDER != "local":
        raise HTTPException(400, "Password is managed by Supabase Auth")
    if not verify_password(body.current_password, p.profile.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    p.profile.password_hash = hash_password(body.new_password)
    audit(db, p.org_id, p.id, "auth.password_changed", "profile", p.id)
    db.commit()
    return {"ok": True}
