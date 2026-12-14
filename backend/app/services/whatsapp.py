"""WhatsApp Business Cloud API client with a clearly-labelled simulator fallback.

When WHATSAPP_ACCESS_TOKEN / WHATSAPP_PHONE_NUMBER_ID are not configured every message is stored
with status `simulated`. A simulated message is NEVER reported as sent or delivered.
"""
import hashlib
import hmac
import logging
import uuid
from dataclasses import dataclass

import httpx

from app.core.config import settings

log = logging.getLogger("danceflow.whatsapp")


@dataclass
class SendResult:
    status: str  # sent|simulated|failed
    provider: str
    provider_message_id: str | None = None
    error: str | None = None
    retryable: bool = False


def normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10:  # Indian local number
        digits = "91" + digits
    return digits or None


def send_message(to: str | None, text: str, template: str | None = None, template_params: list[str] | None = None) -> SendResult:
    to_norm = normalize_phone(to)
    if not to_norm:
        return SendResult(status="failed", provider="none", error="Recipient has no phone number")
    if not settings.whatsapp_live:
        sim_id = f"sim-{uuid.uuid4().hex[:12]}"
        log.info("WhatsApp SIMULATED message", extra={"user": to_norm})
        return SendResult(status="simulated", provider="simulator", provider_message_id=sim_id)

    url = f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
    if template:
        body = {
            "messaging_product": "whatsapp",
            "to": to_norm,
            "type": "template",
            "template": {
                "name": template,
                "language": {"code": "en"},
                "components": [{"type": "body", "parameters": [{"type": "text", "text": p[:1024]} for p in (template_params or [])]}],
            },
        }
    else:
        # Free-form text is only accepted inside the 24h customer-service window; business-initiated
        # messages must use an approved template (configure WHATSAPP_SUMMARY_TEMPLATE).
        body = {"messaging_product": "whatsapp", "to": to_norm, "type": "text", "text": {"preview_url": False, "body": text[:4096]}}
    try:
        resp = httpx.post(url, json=body, headers={"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"}, timeout=20)
    except httpx.HTTPError as exc:
        return SendResult(status="failed", provider="whatsapp_cloud", error=str(exc), retryable=True)
    if resp.status_code >= 400:
        retryable = resp.status_code == 429 or resp.status_code >= 500
        return SendResult(status="failed", provider="whatsapp_cloud", error=resp.text[:500], retryable=retryable)
    data = resp.json()
    msg_id = (data.get("messages") or [{}])[0].get("id")
    return SendResult(status="sent", provider="whatsapp_cloud", provider_message_id=msg_id)


def verify_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Validate Meta's X-Hub-Signature-256 header."""
    if not settings.WHATSAPP_APP_SECRET:
        return False
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = hmac.new(settings.WHATSAPP_APP_SECRET.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.split("=", 1)[1])
