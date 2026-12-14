"""Central notification engine.

notify() writes in-app notifications (idempotent per recipient) and queues outbound WhatsApp/email
deliveries in notification_logs. Outbound deliveries are dispatched to Celery *after* the surrounding
transaction commits, so workers never see uncommitted rows.
"""
import logging
import uuid
from collections.abc import Iterable

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.models import DeliveryStatus, Notification, NotificationLog, NotificationPreference, Profile

log = logging.getLogger("danceflow.notify")

EVENT_TYPES = {
    "project_created": "Project created",
    "task_assigned": "Task assigned",
    "task_completed": "Task completed",
    "submission_created": "Employee submission",
    "video_uploaded": "Video uploaded",
    "submission_approved": "Submission approved",
    "submission_rejected": "Submission rejected",
    "deadline_approaching": "Deadline approaching",
    "task_overdue": "Task overdue",
    "event_scheduled": "Event scheduled",
    "event_changed": "Event changed",
    "student_absent": "Student absent",
    "membership_expiring": "Membership expiring",
    "daily_summary": "Daily operational summary",
    "ai_reminder": "Reminder",
}

# Sent on WhatsApp by default (when the profile opted in) unless the user changes preferences
WHATSAPP_DEFAULT = {"submission_approved", "task_overdue", "daily_summary", "submission_created", "deadline_approaching", "event_scheduled"}


def _prefs(db: Session, profile: Profile, event_type: str) -> tuple[bool, bool, bool]:
    rows = db.scalars(
        select(NotificationPreference).where(
            NotificationPreference.profile_id == profile.id, NotificationPreference.event_type.in_([event_type, "*"])
        )
    ).all()
    specific = next((r for r in rows if r.event_type == event_type), None)
    pref = specific or next((r for r in rows if r.event_type == "*"), None)
    if pref:
        return pref.in_app, pref.whatsapp and profile.whatsapp_opt_in, pref.email
    return True, profile.whatsapp_opt_in and event_type in WHATSAPP_DEFAULT, False


def notify(
    db: Session,
    *,
    org_id: uuid.UUID,
    event_type: str,
    recipients: Iterable[Profile | uuid.UUID | None],
    title: str,
    body: str,
    idem: str,
    link: str | None = None,
    severity: str = "info",
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    whatsapp_text: str | None = None,
    whatsapp_template: str | None = None,
    whatsapp_params: list[str] | None = None,
    force_whatsapp: bool = False,
) -> list[Notification]:
    created: list[Notification] = []
    seen: set[uuid.UUID] = set()
    for r in recipients:
        if r is None:
            continue
        profile = r if isinstance(r, Profile) else db.get(Profile, r)
        if not profile or profile.id in seen or not profile.is_active or profile.organization_id != org_id:
            continue
        seen.add(profile.id)
        key = f"{idem}:{profile.id}"
        if db.scalar(select(Notification.id).where(Notification.idempotency_key == key)):
            continue  # duplicate trigger - already notified
        in_app, wa, mail = _prefs(db, profile, event_type)
        wa = wa or (force_whatsapp and profile.whatsapp_opt_in)
        n = Notification(
            organization_id=org_id, recipient_id=profile.id, type=event_type, title=title, body=body, link=link,
            severity=severity, entity_type=entity_type, entity_id=entity_id, branch_id=branch_id, idempotency_key=key,
            is_read=not in_app,  # muted in-app types are stored as read for history
        )
        db.add(n)
        db.flush()
        created.append(n)
        if wa:
            _queue(db, n, profile, "whatsapp", profile.phone, whatsapp_text or f"*{title}*\n{body}", whatsapp_template, whatsapp_params)
        if mail:
            _queue(db, n, profile, "email", profile.email, f"{title}\n\n{body}", None, None)
    return created


def _queue(db, n: Notification, profile: Profile, channel: str, to: str | None, message: str, template, params) -> None:
    entry = NotificationLog(
        organization_id=n.organization_id, notification_id=n.id, recipient_id=profile.id, channel=channel, to_address=to,
        template=template, message=message, payload={"title": n.title, "template_params": params or []},
        status=DeliveryStatus.QUEUED, provider="pending", idempotency_key=f"{n.idempotency_key}:{channel}",
    )
    db.add(entry)
    db.flush()
    db.info.setdefault("pending_deliveries", []).append(entry.id)


def queue_direct_whatsapp(db: Session, org_id, profile: Profile, message: str, idem: str, template: str | None = None,
                          params: list[str] | None = None) -> NotificationLog | None:
    """Outbound WhatsApp not tied to an in-app notification (e.g. daily summary)."""
    key = f"{idem}:{profile.id}:whatsapp"
    if db.scalar(select(NotificationLog.id).where(NotificationLog.idempotency_key == key)):
        return None
    entry = NotificationLog(organization_id=org_id, recipient_id=profile.id, channel="whatsapp", to_address=profile.phone,
                            template=template, message=message, payload={"template_params": params or []},
                            status=DeliveryStatus.QUEUED, provider="pending", idempotency_key=key)
    db.add(entry)
    db.flush()
    db.info.setdefault("pending_deliveries", []).append(entry.id)
    return entry


@event.listens_for(Session, "after_commit")
def _dispatch_after_commit(session: Session) -> None:
    ids = session.info.pop("pending_deliveries", [])
    if not ids:
        return
    from app.workers.tasks import deliver_notification  # local import avoids a cycle

    for log_id in ids:
        try:
            deliver_notification.delay(str(log_id))
        except Exception:  # broker down: leave queued; the sweeper task retries it
            log.exception("Failed to enqueue delivery %s", log_id)


@event.listens_for(Session, "after_rollback")
def _clear_on_rollback(session: Session) -> None:
    session.info.pop("pending_deliveries", None)


def mark_delivery(entry: NotificationLog, status: str, provider: str, provider_id: str | None = None, error: str | None = None) -> None:
    entry.status = status
    entry.provider = provider
    entry.provider_message_id = provider_id or entry.provider_message_id
    entry.last_error = error
    entry.status_updated_at = utcnow()
    if status in (DeliveryStatus.SENT, DeliveryStatus.SIMULATED):
        entry.sent_at = utcnow()
