from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models import Organization

DEFAULT_TZ = "Asia/Kolkata"


def org_tz(db: Session, org_id) -> ZoneInfo:
    org = db.get(Organization, org_id)
    return ZoneInfo(org.timezone if org and org.timezone else DEFAULT_TZ)


def local_now(tz: ZoneInfo, now: datetime | None = None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(tz)


def local_day_bounds(tz: ZoneInfo, day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=tz)
    return start.astimezone(timezone.utc), (start + timedelta(days=1)).astimezone(timezone.utc)


def combine_local(day: date, t: time, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, t, tzinfo=tz)


def ensure_aware(dt: datetime | None, tz: ZoneInfo) -> datetime | None:
    """API inputs without an offset are interpreted in the organisation timezone."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt
