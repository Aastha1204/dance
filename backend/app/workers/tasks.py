import logging
import uuid
from datetime import timedelta

from sqlalchemy import select

from app.core.db import SessionLocal, utcnow
from app.models import DeliveryStatus, NotificationLog
from app.services import automation
from app.services.email import send_email
from app.services.notifications import mark_delivery
from app.services.whatsapp import send_message
from app.workers.celery_app import celery_app

log = logging.getLogger("danceflow.worker")

MAX_ATTEMPTS = 5
FINAL = {DeliveryStatus.SENT, DeliveryStatus.DELIVERED, DeliveryStatus.READ, DeliveryStatus.SIMULATED, DeliveryStatus.SKIPPED}


class RetryableDeliveryError(Exception):
    pass


def _deliver(log_id: str) -> str:
    with SessionLocal() as db:
        entry = db.get(NotificationLog, uuid.UUID(log_id))
        if entry is None:
            return "missing"
        if entry.status in FINAL or (entry.status == DeliveryStatus.FAILED and entry.attempts >= MAX_ATTEMPTS):
            return entry.status  # idempotent: never send twice
        entry.attempts += 1
        if entry.channel == "whatsapp":
            res = send_message(entry.to_address, entry.message or "", entry.template, (entry.payload or {}).get("template_params"))
        elif entry.channel == "email":
            res = send_email(entry.to_address, (entry.payload or {}).get("title", "Piyush Academy"), entry.message or "")
        else:
            res = None
        if res is None:
            mark_delivery(entry, DeliveryStatus.SKIPPED, "none", error="Unknown channel")
        elif res.status == "failed" and res.retryable and entry.attempts < MAX_ATTEMPTS:
            entry.last_error = res.error
            db.commit()
            raise RetryableDeliveryError(res.error)
        else:
            mark_delivery(entry, res.status, res.provider, res.provider_message_id, res.error)
        db.commit()
        return entry.status


@celery_app.task(name="notifications.deliver", bind=True, max_retries=MAX_ATTEMPTS, acks_late=True)
def deliver_notification(self, log_id: str) -> str:
    try:
        return _deliver(log_id)
    except RetryableDeliveryError as exc:
        if self.request.is_eager:
            return "queued"  # sweeper retries later
        raise self.retry(exc=exc, countdown=min(30 * 2 ** self.request.retries, 900))


@celery_app.task(name="notifications.sweep")
def sweep_stuck_deliveries() -> int:
    """Re-enqueue deliveries left queued (broker outage, eager-mode retry)."""
    cutoff = utcnow() - timedelta(minutes=2)
    with SessionLocal() as db:
        ids = db.scalars(select(NotificationLog.id).where(NotificationLog.status.in_([DeliveryStatus.QUEUED, DeliveryStatus.FAILED]),
                                                          NotificationLog.attempts < MAX_ATTEMPTS, NotificationLog.direction == "outbound",
                                                          NotificationLog.updated_at < cutoff).limit(200)).all()
    for i in ids:
        deliver_notification.delay(str(i))
    return len(ids)


@celery_app.task(name="automation.run")
def run_automation(key: str, org_id: str | None = None) -> dict:
    with SessionLocal() as db:
        return automation.run_job(db, key, uuid.UUID(org_id) if org_id else None)
