from celery import Celery
from celery.schedules import crontab

from app.core.config import settings
from app.core.logging import init_error_tracking

init_error_tracking()

broker = settings.REDIS_URL or "memory://"
celery_app = Celery("danceflow", broker=broker, backend=settings.REDIS_URL or "cache+memory://", include=["app.workers.tasks"])

celery_app.conf.update(
    task_always_eager=not bool(settings.REDIS_URL),  # no Redis -> run inline (dev/test)
    task_eager_propagates=False,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    timezone="Asia/Kolkata",
    enable_utc=True,
    beat_schedule={
        "overdue-detection": {"task": "automation.run", "schedule": crontab(minute="*/15"), "args": ["overdue_detection"]},
        "deadline-reminders": {"task": "automation.run", "schedule": crontab(minute="5,35"), "args": ["deadline_reminders"]},
        "event-reminders": {"task": "automation.run", "schedule": crontab(minute="*/15"), "args": ["event_reminders"]},
        "absence-reconciliation": {"task": "automation.run", "schedule": crontab(minute="*/10"), "args": ["absence_reconciliation"]},
        "membership-expiry": {"task": "automation.run", "schedule": crontab(hour=9, minute=0), "args": ["membership_expiry"]},
        "daily-summary": {"task": "automation.run", "schedule": crontab(hour=8, minute=0), "args": ["daily_summary"]},
        "retry-stuck-deliveries": {"task": "notifications.sweep", "schedule": crontab(minute="*/5")},
    },
)
