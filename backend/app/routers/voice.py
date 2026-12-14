"""Voice / text commands that create calendar events, plus the personal token used by phone shortcuts.

Two ways in:
  * the website's mic button (normal login), and
  * a phone voice assistant / Shortcut / Tasker automation that POSTs the dictated text with `X-Voice-Token`.
A website cannot listen while the phone is locked or the page is closed; the phone's own assistant does the listening
and sends the text here.
"""
import hashlib
import secrets
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import apply_rls_context, get_db
from app.core.deps import get_principal
from app.core.permissions import Principal, build_principal
from app.models import Branch, Profile, Role
from app.routers.events import create_event
from app.schemas.inputs import EventIn
from app.services.audit import audit
from app.services.timeutil import local_now, org_tz
from app.services.voice import parse_command

router = APIRouter(prefix="/api/voice", tags=["voice"])

MANAGE = {Role.OWNER, Role.BRANCH_MANAGER, Role.DEPARTMENT_HEAD}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def voice_principal(request: Request, db: Session = Depends(get_db), x_voice_token: str | None = Header(default=None),
                    x_branch_id: str | None = Header(default=None)) -> Principal:
    """Normal login, or a personal voice token (only accepted on /api/voice/command)."""
    if not x_voice_token:
        return get_principal(request, db, x_branch_id)
    profile = db.scalar(select(Profile).where(Profile.voice_token_hash == _hash(x_voice_token), Profile.deleted_at.is_(None)))
    if not profile or not profile.is_active:
        raise HTTPException(401, "Invalid voice token")
    principal = build_principal(db, profile, x_branch_id)
    apply_rls_context(db, profile.auth_user_id, profile.organization_id, profile.role)
    request.state.principal = principal
    return principal


class CommandIn(BaseModel):
    text: str = Field(min_length=3, max_length=500)
    dry_run: bool = False
    source: str = Field(default="web", pattern="^(web|shortcut)$")


def _ask(missing: list[str], draft) -> tuple[str, str]:
    names = {"date": "the date", "time": "the time", "branch": "the branch"}
    need = ", ".join(names[m] for m in missing)
    hi = {"date": "तारीख", "time": "समय", "branch": "ब्रांच"}
    extra = f" (I found several branches: {', '.join(draft.ambiguous_branches)})" if draft.ambiguous_branches else ""
    return (f"I could not find {need}. Nothing was added. Please say it again with {need}.{extra}",
            "मुझे " + ", ".join(hi[m] for m in missing) + " समझ नहीं आई। कुछ भी जोड़ा नहीं गया। कृपया दोबारा बोलिए।")


@router.post("/command")
def command(body: CommandIn, request: Request, p: Principal = Depends(voice_principal), db: Session = Depends(get_db)):
    tz = org_tz(db, p.org_id)
    branches = [(str(b.id), b.name) for b in db.scalars(select(Branch).where(
        Branch.organization_id == p.org_id, Branch.id.in_(p.branch_ids), Branch.deleted_at.is_(None)))]
    draft = parse_command(body.text, branches, local_now(tz).date(), str(p.selected_branch_id) if p.selected_branch_id else None)
    # No branch spoken: save it under the first branch and say so, rather than losing the reminder.
    assumed = None
    if not draft.branch_id and not draft.ambiguous_branches and branches:
        draft.branch_id, assumed = min(branches, key=lambda b: b[1])
        draft.branch_name = assumed
        draft.missing.remove("branch")
        draft.title = f"{draft.title} - {assumed}"
    note = f" No branch was said, so it is saved under {assumed}." if assumed else ""
    note_hi = f" ब्रांच नहीं बताई, इसलिए {assumed} में रखा है।" if assumed else ""
    out = {"transcript": body.text, "draft": draft.public()}
    if not draft.ok:
        en, hi = _ask(draft.missing, draft)
        return out | {"status": "needs_info", "message": en, "message_hi": hi}
    if p.role not in MANAGE:
        return out | {"status": "forbidden", "message": "Only owners, branch managers and department heads can add events by voice.",
                      "message_hi": "सिर्फ़ owner, branch manager और department head आवाज़ से इवेंट जोड़ सकते हैं।"}
    when = f"{draft.start:%a %d %b %Y, %I:%M %p}"
    if body.dry_run:
        return out | {"status": "preview", "message": f"Would add: {draft.title} on {when}.{note}"}
    payload = EventIn(title=draft.title, category=draft.category, branch_id=uuid.UUID(draft.branch_id), start_at=draft.start.replace(tzinfo=tz),
                      end_at=draft.end.replace(tzinfo=tz), description=f"Added by voice ({body.source}): \"{draft.transcript}\"",
                      assignee_ids=[p.id])
    try:
        ev = create_event(payload, request, p, db)
    except HTTPException as exc:
        db.rollback()
        if exc.status_code == 409:
            return out | {"status": "conflict", "conflicts": exc.detail,
                          "message": f"{draft.title} on {when} clashes with an existing booking, so it was NOT added. Nothing was changed.",
                          "message_hi": "यह समय पहले से बुक है, इसलिए इवेंट नहीं जोड़ा गया। कुछ भी बदला नहीं गया।"}
        if exc.status_code == 403:
            return out | {"status": "forbidden", "message": "You do not have permission to add events for that branch.",
                          "message_hi": "आपको इस ब्रांच में इवेंट जोड़ने की अनुमति नहीं है।"}
        raise
    audit(db, p.org_id, p.id, "event.voice_created", "event", uuid.UUID(ev["id"]), branch_id=uuid.UUID(draft.branch_id),
          summary=f"{body.source}: {draft.transcript[:200]}")
    db.commit()
    return out | {"status": "created", "event": ev,
                  "message": f"Added: {draft.title} on {when}. You will get reminders about a day before and an hour before.{note}",
                  "message_hi": f"जोड़ दिया: {draft.title}, {when}। एक दिन पहले और एक घंटा पहले याद दिलाया जाएगा।{note_hi}"}


@router.get("/token")
def token_status(p: Principal = Depends(get_principal)):
    return {"has_token": bool(p.profile.voice_token_hash)}


@router.post("/token")
def create_token(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Create (or replace) your personal phone-shortcut token. It is shown once and stored only as a hash."""
    if p.role not in MANAGE:
        raise HTTPException(403, "Only owners, branch managers and department heads can use voice commands")
    token = "vc_" + secrets.token_urlsafe(32)
    p.profile.voice_token_hash = _hash(token)
    audit(db, p.org_id, p.id, "voice.token_created", "profile", p.id, summary="Voice shortcut token created")
    db.commit()
    return {"token": token, "note": "Copy it now; it cannot be shown again. Creating a new token revokes the old one."}


@router.delete("/token")
def revoke_token(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    p.profile.voice_token_hash = None
    audit(db, p.org_id, p.id, "voice.token_revoked", "profile", p.id, summary="Voice shortcut token revoked")
    db.commit()
    return {"ok": True}
