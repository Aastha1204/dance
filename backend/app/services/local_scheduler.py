"""Reminder loop for single-computer use (no Redis, so no Celery beat). Production uses Celery beat instead."""
import logging
import threading

from app.core.db import SessionLocal
from app.services import automation

log = logging.getLogger("danceflow.scheduler")
JOBS = ("event_reminders", "deadline_reminders", "overdue_detection")
_stop = threading.Event()


def run_once() -> None:
    for key in JOBS:
        try:
            with SessionLocal() as db:
                automation.run_job(db, key)
        except Exception:
            log.exception("local scheduler: %s failed", key)


def _loop(interval: int) -> None:
    while not _stop.wait(10):
        run_once()
        if _stop.wait(interval):
            return


def start(interval: int = 300) -> None:
    _stop.clear()
    threading.Thread(target=_loop, args=(interval,), daemon=True, name="local-scheduler").start()


def stop() -> None:
    _stop.set()
