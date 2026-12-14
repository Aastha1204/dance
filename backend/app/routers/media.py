"""Secure media uploads: signed URL -> direct browser upload -> completion check."""
import uuid

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db, utcnow
from app.core.deps import get_principal
from app.core.permissions import Principal
from app.core.security import verify_signed_payload
from app.models import Event, MediaFile, Task, TaskSubmission
from app.routers.work import _reviewers
from app.schemas import ser
from app.schemas.inputs import UploadRequestIn
from app.services import storage
from app.services.audit import audit
from app.services.notifications import notify

router = APIRouter(prefix="/api/media", tags=["media"])


def _authorize_target(db: Session, p: Principal, body: UploadRequestIn) -> dict:
    """Resolve and permission-check what the file is attached to."""
    task_id, project_id = body.task_id, body.project_id
    if body.submission_id:
        s = db.get(TaskSubmission, body.submission_id)
        if not s or s.organization_id != p.org_id:
            raise HTTPException(404, "Submission not found")
        if s.submitted_by != p.id:
            raise HTTPException(403, "Only the submitter can attach evidence to a submission")
        if s.status not in ("submitted", "under_review"):
            raise HTTPException(409, "Submission already reviewed")
        task_id, project_id = s.task_id, s.project_id
    if task_id:
        t = p.ensure_task_visible(db, db.get(Task, task_id))
        project_id = project_id or t.project_id
    if body.event_id:
        ev = db.scalar(select(Event).where(Event.id == body.event_id, *p.events_clause()))
        if not ev:
            raise HTTPException(404, "Event not found")
    if not (task_id or body.event_id or body.submission_id or project_id):
        raise HTTPException(422, "Attach the file to a task, submission, project or event")
    return {"task_id": task_id, "project_id": project_id, "submission_id": body.submission_id, "event_id": body.event_id}


@router.post("/upload-url", status_code=201)
def request_upload(body: UploadRequestIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    kind = storage.kind_for_mime(body.mime_type)
    if not kind:
        raise HTTPException(415, "Unsupported file type. Videos must be MP4; images JPG/PNG/WEBP; documents PDF/TXT/DOCX.")
    if kind == "video" and not body.file_name.lower().endswith(".mp4"):
        raise HTTPException(415, "Video files must have the .mp4 extension")
    if body.size_bytes > storage.max_bytes(kind):
        raise HTTPException(413, f"File too large. Max {storage.max_bytes(kind) // (1024 * 1024)} MB for {kind}")
    target = _authorize_target(db, p, body)
    path = storage.build_path(p.org_id, kind, body.file_name, body.mime_type)
    m = MediaFile(organization_id=p.org_id, uploaded_by=p.id, bucket=storage.settings.STORAGE_BUCKET, storage_path=path,
                  storage_backend=storage.backend_name(), file_name=storage.safe_name(body.file_name), mime_type=body.mime_type,
                  size_bytes=body.size_bytes, kind=kind, status="pending", **target)
    db.add(m)
    db.flush()
    try:
        signed = storage.create_upload_url(path, body.mime_type, m.id)
    except Exception as exc:
        db.rollback()
        raise HTTPException(502, f"Storage unavailable: {exc}")
    db.commit()
    return {"media_id": str(m.id), "max_bytes": storage.max_bytes(kind), **signed}


@router.post("/{media_id}/complete")
def complete_upload(media_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    m = db.get(MediaFile, media_id)
    if not m or m.organization_id != p.org_id or m.uploaded_by != p.id:
        raise HTTPException(404, "Upload not found")
    if m.status == "uploaded":
        return ser.media(m)
    size = storage.stored_size(m.storage_path)
    if size is None:
        raise HTTPException(409, "File not found in storage yet; finish the upload first")
    if size > storage.max_bytes(m.kind):
        storage.delete_object(m.storage_path)
        m.deleted_at = utcnow()
        db.commit()
        raise HTTPException(413, "Uploaded file exceeds the size limit and was removed")
    m.size_bytes, m.status, m.uploaded_at = size, "uploaded", utcnow()
    audit(db, p.org_id, p.id, "media.uploaded", "media_file", m.id, summary=f"{m.kind}: {m.file_name}")
    if m.kind == "video" and m.task_id:
        t = db.get(Task, m.task_id)
        notify(db, org_id=p.org_id, event_type="video_uploaded", recipients=_reviewers(db, t), title=f"Video proof uploaded: {t.title}",
               body=f"{p.profile.full_name} uploaded {m.file_name} ({size / 1_048_576:.1f} MB).", idem=f"video:{m.id}",
               link=f"/submissions?id={m.submission_id}" if m.submission_id else f"/tasks/{t.id}", entity_type="media_file",
               entity_id=m.id, branch_id=t.branch_id)
    db.commit()
    return ser.media(m)


def _can_view(db: Session, p: Principal, m: MediaFile) -> bool:
    if m.uploaded_by == p.id:
        return True
    if m.submission_id:
        return bool(db.scalar(select(TaskSubmission.id).where(TaskSubmission.id == m.submission_id, *p.submissions_clause())))
    if m.task_id:
        return bool(db.scalar(select(Task.id).where(Task.id == m.task_id, *p.tasks_clause())))
    if m.event_id:
        return bool(db.scalar(select(Event.id).where(Event.id == m.event_id, *p.events_clause())))
    return p.is_owner


@router.get("/{media_id}/download-url")
def download_url(media_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    m = db.get(MediaFile, media_id)
    if not m or m.organization_id != p.org_id or m.deleted_at or m.status != "uploaded" or not _can_view(db, p, m):
        raise HTTPException(404, "File not found")
    return {"url": storage.create_download_url(m.storage_path, m.file_name), "expires_in": 900}


@router.delete("/{media_id}")
def delete_media(media_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    m = db.get(MediaFile, media_id)
    if not m or m.organization_id != p.org_id or m.deleted_at:
        raise HTTPException(404, "File not found")
    if m.uploaded_by != p.id and not p.is_owner:
        raise HTTPException(403, "Only the uploader or the owner can delete this file")
    storage.delete_object(m.storage_path)
    m.deleted_at = utcnow()
    audit(db, p.org_id, p.id, "media.deleted", "media_file", m.id, summary=m.file_name)
    db.commit()
    return {"ok": True}


# ---------------- local storage endpoints (dev/demo only; Supabase Storage replaces these in production)
@router.put("/local/upload", include_in_schema=False)
async def local_upload(token: str, request: Request):
    try:
        claims = verify_signed_payload(token)
    except jwt.PyJWTError:
        raise HTTPException(403, "Invalid or expired upload URL")
    if claims.get("op") != "upload":
        raise HTTPException(403, "Invalid upload URL")
    if request.headers.get("content-type", "").split(";")[0] != claims["mime"]:
        raise HTTPException(415, "Content-Type does not match the requested upload")
    path = storage.local_path(claims["path"])
    if path.exists():
        raise HTTPException(409, "Upload URL already used")
    path.parent.mkdir(parents=True, exist_ok=True)
    kind = storage.kind_for_mime(claims["mime"])
    limit = storage.max_bytes(kind)
    written = 0
    head = b""
    with open(path, "wb") as f:
        async for chunk in request.stream():
            if len(head) < 16:
                head += chunk[:16]
            written += len(chunk)
            if written > limit:
                f.close()
                path.unlink(missing_ok=True)
                raise HTTPException(413, "File too large")
            f.write(chunk)
    if kind == "video" and b"ftyp" not in head[:16]:
        path.unlink(missing_ok=True)
        raise HTTPException(415, "File content is not a valid MP4")
    return {"ok": True, "bytes": written}


@router.get("/local/download", include_in_schema=False)
def local_download(token: str):
    try:
        claims = verify_signed_payload(token)
    except jwt.PyJWTError:
        raise HTTPException(403, "Invalid or expired download URL")
    if claims.get("op") != "download":
        raise HTTPException(403, "Invalid download URL")
    path = storage.local_path(claims["path"])
    if not path.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(path, filename=claims.get("name"), headers={"Cache-Control": "private, max-age=600"})
