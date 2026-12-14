"""Conflict detection and recurrence expansion for events and studio bookings."""
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.models import Event, EventAssignment, Profile, StudioBooking

MAX_OCCURRENCES = 104


def expand_recurrence(start: datetime, end: datetime, recurrence: dict | None, tz: ZoneInfo) -> list[tuple[datetime, datetime]]:
    """Weekly recurrence evaluated in local time so a 6pm class stays 6pm across DST changes."""
    if not recurrence:
        return [(start, end)]
    if recurrence.get("freq") != "weekly":
        raise HTTPException(422, "Only weekly recurrence is supported")
    weekdays = sorted(set(int(d) for d in recurrence.get("by_weekday") or [start.astimezone(tz).weekday()]))
    if any(d < 0 or d > 6 for d in weekdays):
        raise HTTPException(422, "by_weekday must contain 0 (Mon) .. 6 (Sun)")
    until = recurrence.get("until")
    count = recurrence.get("count")
    if not until and not count:
        raise HTTPException(422, "Recurrence needs 'until' (YYYY-MM-DD) or 'count'")
    until_d = date.fromisoformat(until) if until else None
    local_start = start.astimezone(tz)
    duration = end - start
    out: list[tuple[datetime, datetime]] = []
    day = local_start.date()
    while len(out) < MAX_OCCURRENCES:
        if until_d and day > until_d:
            break
        if count and len(out) >= int(count):
            break
        if day.weekday() in weekdays:
            s = datetime.combine(day, local_start.timetz().replace(tzinfo=None), tzinfo=tz)
            out.append((s, s + duration))
        day += timedelta(days=1)
        if (day - local_start.date()).days > 3 * 366:
            break
    return out


def find_conflicts(
    db: Session,
    org_id: uuid.UUID,
    windows: list[tuple[datetime, datetime]],
    profile_ids: list[uuid.UUID],
    studio_id: uuid.UUID | None,
    exclude_event_ids: set[uuid.UUID] | None = None,
    exclude_booking_ids: set[uuid.UUID] | None = None,
) -> dict:
    exclude_event_ids = exclude_event_ids or set()
    exclude_booking_ids = exclude_booking_ids or set()
    employee, studio = [], []
    for start, end in windows:
        if profile_ids:
            q = (
                select(Event, EventAssignment.profile_id)
                .join(EventAssignment, EventAssignment.event_id == Event.id)
                .where(
                    Event.organization_id == org_id,
                    Event.deleted_at.is_(None),
                    Event.status != "cancelled",
                    EventAssignment.profile_id.in_(profile_ids),
                    Event.start_at < end,
                    Event.end_at > start,
                )
            )
            if exclude_event_ids:
                q = q.where(Event.id.not_in(exclude_event_ids))
            for ev, pid in db.execute(q).unique().all():
                prof = db.get(Profile, pid)
                employee.append({"profile_id": str(pid), "employee": prof.full_name if prof else None, "event_id": str(ev.id),
                                 "event_title": ev.title, "start_at": ev.start_at.isoformat(), "end_at": ev.end_at.isoformat()})
        if studio_id:
            q = select(StudioBooking).where(
                StudioBooking.studio_id == studio_id,
                StudioBooking.status == "confirmed",
                and_(StudioBooking.start_at < end, StudioBooking.end_at > start),
            )
            if exclude_event_ids:
                q = q.where((StudioBooking.event_id.is_(None)) | (StudioBooking.event_id.not_in(exclude_event_ids)))
            if exclude_booking_ids:
                q = q.where(StudioBooking.id.not_in(exclude_booking_ids))
            for b in db.scalars(q):
                studio.append({"booking_id": str(b.id), "title": b.title, "type": b.booking_type,
                               "start_at": b.start_at.isoformat(), "end_at": b.end_at.isoformat()})
    return {"employee": employee, "studio": studio}


def raise_if_conflicts(conflicts: dict, allow_employee_conflicts: bool) -> None:
    """Studio double-booking is never allowed. Employee clashes need explicit override."""
    if conflicts["studio"] or (conflicts["employee"] and not allow_employee_conflicts):
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Scheduling conflict detected. Nothing was saved.",
                "studio_conflicts": conflicts["studio"],
                "employee_conflicts": conflicts["employee"],
                "can_override_employee_conflicts": not conflicts["studio"],
            },
        )
