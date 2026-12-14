"""Private media storage. Supabase Storage (signed URLs) in production; a local signed-URL store in dev.

Browsers upload directly to the signed URL (raw PUT body), never through a JSON API request.
"""
import os
import re
import uuid
from pathlib import Path

import httpx

from app.core.config import settings
from app.core.security import sign_payload

ALLOWED = {
    "video": {"video/mp4": ".mp4"},
    "image": {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"},
    "document": {"application/pdf": ".pdf", "text/plain": ".txt",
                 "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx"},
}


def max_bytes(kind: str) -> int:
    mb = {"video": settings.MAX_VIDEO_MB, "image": settings.MAX_IMAGE_MB, "document": settings.MAX_DOC_MB}[kind]
    return mb * 1024 * 1024


def kind_for_mime(mime: str) -> str | None:
    for kind, mimes in ALLOWED.items():
        if mime in mimes:
            return kind
    return None


def safe_name(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(name))[:120]
    return base or "file"


def build_path(org_id: uuid.UUID, kind: str, file_name: str, mime: str) -> str:
    ext = ALLOWED[kind][mime]
    stem = Path(safe_name(file_name)).stem
    return f"{org_id}/{kind}/{uuid.uuid4().hex}/{stem}{ext}"


def backend_name() -> str:
    return "supabase" if settings.supabase_storage else "local"


def _sb_headers() -> dict:
    return {"Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}", "apikey": settings.SUPABASE_SERVICE_ROLE_KEY or ""}


def create_upload_url(path: str, mime: str, media_id: uuid.UUID) -> dict:
    if settings.supabase_storage:
        url = f"{settings.SUPABASE_URL}/storage/v1/object/upload/sign/{settings.STORAGE_BUCKET}/{path}"
        resp = httpx.post(url, headers=_sb_headers(), json={}, timeout=20)
        resp.raise_for_status()
        signed = resp.json()["url"]  # "/object/upload/sign/<bucket>/<path>?token=..."
        return {"upload_url": f"{settings.SUPABASE_URL}/storage/v1{signed}", "method": "PUT",
                "headers": {"Content-Type": mime, "x-upsert": "false"}, "backend": "supabase"}
    token = sign_payload({"media_id": str(media_id), "path": path, "op": "upload", "mime": mime}, minutes=30)
    return {"upload_url": f"{settings.PUBLIC_API_URL}/api/media/local/upload?token={token}", "method": "PUT",
            "headers": {"Content-Type": mime}, "backend": "local"}


def create_download_url(path: str, file_name: str, minutes: int = 15) -> str:
    if settings.supabase_storage:
        url = f"{settings.SUPABASE_URL}/storage/v1/object/sign/{settings.STORAGE_BUCKET}/{path}"
        resp = httpx.post(url, headers=_sb_headers(), json={"expiresIn": minutes * 60}, timeout=20)
        resp.raise_for_status()
        return f"{settings.SUPABASE_URL}/storage/v1{resp.json()['signedURL']}"
    token = sign_payload({"path": path, "op": "download", "name": file_name}, minutes=minutes)
    return f"/api/media/local/download?token={token}"


def stored_size(path: str) -> int | None:
    """Confirms the object exists after the browser upload. Returns size in bytes or None."""
    if settings.supabase_storage:
        url = f"{settings.SUPABASE_URL}/storage/v1/object/authenticated/{settings.STORAGE_BUCKET}/{path}"
        resp = httpx.head(url, headers=_sb_headers(), timeout=20)
        if resp.status_code != 200:
            return None
        return int(resp.headers.get("content-length", "0"))
    p = local_path(path)
    return p.stat().st_size if p.exists() else None


def local_path(path: str) -> Path:
    root = Path(settings.LOCAL_MEDIA_DIR).resolve()
    full = (root / path).resolve()
    if root not in full.parents:
        raise ValueError("Invalid storage path")
    return full


def delete_object(path: str) -> None:
    if settings.supabase_storage:
        httpx.request("DELETE", f"{settings.SUPABASE_URL}/storage/v1/object/{settings.STORAGE_BUCKET}",
                      headers=_sb_headers(), json={"prefixes": [path]}, timeout=20)
        return
    p = local_path(path)
    if p.exists():
        p.unlink()
