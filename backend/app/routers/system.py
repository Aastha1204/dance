"""Notifications, AI assistant, analytics/reports, WhatsApp integration and automation controls."""
import csv
import io
import json
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.deps import get_principal, require_roles
from app.core.permissions import Principal
from app.models import AIInteractionLog, AutomationRule, Event, Notification, NotificationLog, NotificationPreference, Profile, Role
from app.routers._common import PageParams, paginate
from app.schemas import ser
from app.schemas.inputs import AskIn, ConfirmIn, PreferenceIn, RulePatch, WhatsAppTestIn
from app.services import analytics, automation
from app.services.ai import assistant, insights
from app.services.event_template import TEMPLATE_BODY, event_whatsapp
from app.services.notifications import EVENT_TYPES, queue_direct_whatsapp
from app.services.timeutil import local_now, org_tz
from app.services.whatsapp import verify_signature

router = APIRouter(tags=["notifications, AI, analytics, integrations"])
OWNER = require_roles(Role.OWNER)


# ================================================================ notifications
@router.get("/api/notifications")
def list_notifications(unread: bool = False, params: PageParams = Depends(), p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = select(Notification).where(Notification.recipient_id == p.id)
    if unread:
        q = q.where(Notification.is_read.is_(False))
    return paginate(db, q.order_by(Notification.created_at.desc()), params, ser.notification)


@router.get("/api/notifications/unread-count")
def unread_count(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return {"unread": db.scalar(select(func.count()).select_from(Notification).where(Notification.recipient_id == p.id,
                                                                                    Notification.is_read.is_(False))) or 0}


@router.post("/api/notifications/{notification_id}/read")
def mark_read(notification_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    n = db.get(Notification, notification_id)
    if not n or n.recipient_id != p.id:
        raise HTTPException(404, "Notification not found")
    n.is_read, n.read_at = True, utcnow()
    db.commit()
    return {"ok": True}


@router.post("/api/notifications/read-all")
def read_all(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    db.execute(update(Notification).where(Notification.recipient_id == p.id, Notification.is_read.is_(False))
               .values(is_read=True, read_at=utcnow()))
    db.commit()
    return {"ok": True}


@router.get("/api/notifications/preferences")
def get_prefs(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = {r.event_type: r for r in db.scalars(select(NotificationPreference).where(NotificationPreference.profile_id == p.id))}
    from app.services.notifications import WHATSAPP_DEFAULT
    return {"whatsapp_opt_in": p.profile.whatsapp_opt_in, "phone": p.profile.phone, "preferences": [
        {"event_type": k, "label": v, "in_app": rows[k].in_app if k in rows else True,
         "whatsapp": rows[k].whatsapp if k in rows else k in WHATSAPP_DEFAULT, "email": rows[k].email if k in rows else False}
        for k, v in EVENT_TYPES.items()]}


@router.put("/api/notifications/preferences")
def set_prefs(body: list[PreferenceIn], p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    for item in body:
        if item.event_type not in EVENT_TYPES and item.event_type != "*":
            raise HTTPException(422, f"Unknown event type {item.event_type}")
        row = db.scalar(select(NotificationPreference).where(NotificationPreference.profile_id == p.id,
                                                             NotificationPreference.event_type == item.event_type))
        if not row:
            row = NotificationPreference(organization_id=p.org_id, profile_id=p.id, event_type=item.event_type)
            db.add(row)
        row.in_app, row.whatsapp, row.email = item.in_app, item.whatsapp, item.email
    db.commit()
    return {"ok": True}


@router.get("/api/notifications/deliveries")
def deliveries(channel: str | None = None, status: str | None = None, mine: bool = False, params: PageParams = Depends(),
               p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Outbound/inbound message log (WhatsApp simulator view). Owners see the whole organisation."""
    q = select(NotificationLog).where(NotificationLog.organization_id == p.org_id)
    if mine or not p.is_owner:
        q = q.where(NotificationLog.recipient_id == p.id)
    if channel:
        q = q.where(NotificationLog.channel == channel)
    if status:
        q = q.where(NotificationLog.status == status)
    names = {x.id: x.full_name for x in db.scalars(select(Profile).where(Profile.organization_id == p.org_id))}
    return paginate(db, q.order_by(NotificationLog.created_at.desc()), params,
                    lambda l: ser.delivery(l) | {"recipient": names.get(l.recipient_id)})


@router.post("/api/notifications/deliveries/{log_id}/handoff")
def delivery_handoff(log_id: uuid.UUID, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Record that a simulated WhatsApp message was opened in the user's own WhatsApp (wa.me link).

    This does NOT mean WhatsApp delivered it: the status becomes `handed_off`, which the UI labels as unconfirmed.
    """
    entry = db.scalar(select(NotificationLog).where(NotificationLog.id == log_id, NotificationLog.organization_id == p.org_id))
    if not entry or (entry.recipient_id != p.id and not p.is_owner):
        raise HTTPException(404, "Delivery not found")
    if entry.channel != "whatsapp" or entry.status not in ("simulated", "handed_off"):
        raise HTTPException(409, "Only simulated WhatsApp messages can be handed off")
    entry.status = "handed_off"
    entry.status_updated_at = utcnow()
    db.commit()
    return ser.delivery(entry)


# ================================================================ AI
@router.post("/api/ai/ask")
def ai_ask(body: AskIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    history = [h for h in body.history if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str)]
    return assistant.ask(db, p, body.question, history)


@router.post("/api/ai/confirm")
def ai_confirm(body: ConfirmIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    result = assistant.confirm_action(db, p, body.interaction_id, body.action_id)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result


@router.get("/api/ai/insights")
def ai_insights(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return {"generated_at": utcnow().isoformat(), "source": "rules over live database metrics", "insights": insights.generate(db, p)}


@router.get("/api/ai/daily-summary")
def ai_daily_summary(p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER)), db: Session = Depends(get_db)):
    text, data = automation.build_daily_summary(db, p.profile)
    return {"text": text, "data": data}


@router.post("/api/ai/daily-summary/send")
def send_daily_summary(p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    """Generate today's summary now and send it to owners (in-app + WhatsApp/simulator)."""
    return automation.run_job(db, "daily_summary", p.org_id)


@router.get("/api/ai/logs")
def ai_logs(params: PageParams = Depends(), p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    q = select(AIInteractionLog).where(AIInteractionLog.organization_id == p.org_id)
    if not p.is_owner:
        q = q.where(AIInteractionLog.profile_id == p.id)
    return paginate(db, q.order_by(AIInteractionLog.created_at.desc()), params,
                    lambda r: {"id": str(r.id), "question": r.question, "answer": r.answer, "mode": r.mode, "model": r.model,
                               "tool_calls": r.tool_calls, "latency_ms": r.latency_ms, "error": r.error, "at": r.created_at.isoformat()})


# ================================================================ analytics
@router.get("/api/analytics/dashboard")
def dashboard(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    today = local_now(org_tz(db, p.org_id)).date()
    approvals = analytics.pending_approvals(db, p, limit=10)
    return {
        "kpis": analytics.kpis(db, p),
        "branch_performance": analytics.branch_performance(db, p),
        "todays_events": analytics.today_events(db, p),
        "projects": analytics.project_progress(db, p, limit=12),
        "deadlines": analytics.upcoming_deadlines(db, p, 7, limit=10),
        "overdue": analytics.overdue_tasks(db, p, limit=10),
        "employee_activity": analytics.employee_submissions(db, p, today),
        "pending_approvals": approvals,
        "attendance_today": analytics.attendance_summary(db, p, today, today),
        "attendance_trend": analytics.attendance_summary(db, p, today - timedelta(days=13), today)["daily"],
        "insights": insights.generate(db, p),
        "recent_activity": analytics.recent_activity(db, p, 25),
    }


def _range(start: date | None, end: date | None, db: Session, p: Principal) -> tuple[date, date]:
    today = local_now(org_tz(db, p.org_id)).date()
    end = end or today
    start = start or end - timedelta(days=29)
    if start > end:
        raise HTTPException(422, "start must be before end")
    return start, end


REPORTS = {
    "branch_performance": lambda db, p, s, e: analytics.branch_performance(db, p, (e - s).days + 1),
    "employee_productivity": lambda db, p, s, e: analytics.employee_productivity(db, p, s, e),
    "department_performance": lambda db, p, s, e: analytics.department_performance(db, p),
    "project_completion": lambda db, p, s, e: analytics.project_progress(db, p, limit=1000),
    "events": lambda db, p, s, e: [analytics.event_brief(x, org_tz(db, p.org_id)) for x in _events(db, p, s, e)],
    "attendance": lambda db, p, s, e: analytics.attendance_summary(db, p, s, e)["by_batch"],
    "attendance_daily": lambda db, p, s, e: analytics.attendance_summary(db, p, s, e)["daily"],
    "finance": lambda db, p, s, e: analytics.finance_summary(db, p, s, e)["monthly"],
    "finance_categories": lambda db, p, s, e: analytics.finance_summary(db, p, s, e)["by_category"],
    "memberships": lambda db, p, s, e: analytics.expiring_memberships(db, p, 60)["memberships"],
    "pending_work": lambda db, p, s, e: analytics.pending_tasks(db, p, limit=1000)["tasks"],
    "overdue_work": lambda db, p, s, e: analytics.overdue_tasks(db, p, limit=1000)["tasks"],
}


def _events(db, p, s, e):
    from datetime import datetime, timezone

    from app.models import Event
    s0 = datetime.combine(s, datetime.min.time(), tzinfo=timezone.utc)
    e0 = datetime.combine(e + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    return db.scalars(select(Event).where(*p.events_clause(), Event.start_at >= s0, Event.start_at < e0).order_by(Event.start_at)).all()


@router.get("/api/analytics/overview")
def analytics_overview(start: date | None = None, end: date | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    s, e = _range(start, end, db, p)
    return {
        "from": s.isoformat(), "to": e.isoformat(),
        "branch_performance": analytics.branch_performance(db, p, (e - s).days + 1),
        "employee_productivity": analytics.employee_productivity(db, p, s, e),
        "department_performance": analytics.department_performance(db, p),
        "projects": analytics.project_progress(db, p, limit=200),
        "attendance": analytics.attendance_summary(db, p, s, e),
        "finance": analytics.finance_summary(db, p, s, e),
        "memberships": analytics.membership_status(db, p),
        "events": analytics.event_stats(db, p, s, e),
        "pending": analytics.pending_tasks(db, p, limit=0)["total"],
        "overdue": analytics.overdue_tasks(db, p, limit=0)["total"],
    }


@router.get("/api/analytics/export")
def export_report(report: str, format: str = Query("csv", pattern="^(csv|pdf)$"), start: date | None = None, end: date | None = None,
                  p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    if report not in REPORTS:
        raise HTTPException(422, f"Unknown report. Options: {', '.join(REPORTS)}")
    s, e = _range(start, end, db, p)
    rows = REPORTS[report](db, p, s, e)
    rows = [{k: (", ".join(v) if isinstance(v, list) else v) for k, v in r.items() if not isinstance(v, dict)} for r in rows]
    fname = f"danceflow_{report}_{s}_{e}"
    if format == "csv":
        buf = io.StringIO()
        if rows:
            w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{fname}.csv"'})
    return Response(_pdf(report, s, e, rows, p), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{fname}.pdf"'})


def _pdf(report: str, s: date, e: date, rows: list[dict], p: Principal) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    story = [Paragraph(f"Piyush Academy - {report.replace('_', ' ').title()}", styles["Title"]),
             Paragraph(f"Period {s} to {e} - generated {utcnow():%Y-%m-%d %H:%M} UTC by {p.profile.full_name}", styles["Normal"]),
             Spacer(1, 12)]
    if not rows:
        story.append(Paragraph("No data for this period.", styles["Normal"]))
    else:
        cols = [c for c in rows[0].keys() if c not in ("id", "branch_id", "task_id")][:10]
        cell = styles["BodyText"]
        cell.fontSize = 7
        data = [[c.replace("_", " ").title() for c in cols]] + [[Paragraph(str(r.get(c, "") if r.get(c) is not None else ""), cell) for c in cols]
                                                              for r in rows[:500]]
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e1b4b")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("FONTSIZE", (0, 0), (-1, -1), 7), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f4f8")])]))
        story.append(t)
    doc.build(story)
    return buf.getvalue()


# ================================================================ WhatsApp Cloud API
@router.get("/api/integrations/whatsapp/status")
def wa_status(p: Principal = Depends(get_principal)):
    return {"mode": "live" if settings.whatsapp_live else "simulator", "webhook_verification": bool(settings.WHATSAPP_VERIFY_TOKEN),
            "signature_verification": bool(settings.WHATSAPP_APP_SECRET), "summary_template": settings.WHATSAPP_SUMMARY_TEMPLATE,
            "note": None if settings.whatsapp_live else "SIMULATOR: messages are recorded but NOT delivered to any phone."}


@router.post("/api/integrations/whatsapp/demo")
def wa_demo(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Send yourself the event template, filled from your next event (or a sample). Simulated without credentials."""
    ev = db.scalar(select(Event).where(*p.events_clause(), Event.start_at > utcnow(), Event.status.in_(["scheduled", "confirmed"]))
                   .order_by(Event.start_at).limit(1))
    if ev:
        kw = event_whatsapp(ev.title, f"{ev.start_at.astimezone(org_tz(db, p.org_id)):%a %d %b, %I:%M %p}", ev.venue or ev.branch.name)
    else:
        kw = event_whatsapp("Dance class", "Mon 28 Dec, 05:00 PM", "Andheri")
    entry = queue_direct_whatsapp(db, p.org_id, p.profile, kw["whatsapp_text"], f"wa-demo:{uuid.uuid4().hex}",
                                  template=kw["whatsapp_template"], params=kw["whatsapp_params"])
    db.commit()
    db.refresh(entry)
    return {"template": TEMPLATE_BODY, "message": kw["whatsapp_text"], "delivery": ser.delivery(entry) if hasattr(ser, "delivery") else {"id": str(entry.id), "to": entry.to_address, "message": entry.message, "status": entry.status}}


@router.get("/api/integrations/whatsapp/webhook", response_class=PlainTextResponse)
def wa_verify(hub_mode: str = Query(None, alias="hub.mode"), hub_token: str = Query(None, alias="hub.verify_token"),
              hub_challenge: str = Query(None, alias="hub.challenge")):
    if settings.WHATSAPP_VERIFY_TOKEN and hub_mode == "subscribe" and hub_token == settings.WHATSAPP_VERIFY_TOKEN:
        return hub_challenge or ""
    raise HTTPException(403, "Verification failed")


@router.post("/api/integrations/whatsapp/webhook")
async def wa_webhook(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    if not verify_signature(raw, request.headers.get("x-hub-signature-256")):
        raise HTTPException(401, "Invalid signature")
    payload = json.loads(raw or b"{}")
    updated, inbound = 0, 0
    order = ["queued", "sent", "delivered", "read"]
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            for st in value.get("statuses", []):
                log = db.scalar(select(NotificationLog).where(NotificationLog.provider_message_id == st.get("id")))
                if not log:
                    continue
                new = st.get("status")
                if new == "failed":
                    log.status, log.last_error = "failed", json.dumps(st.get("errors"))[:500]
                elif new in order and (log.status not in order or order.index(new) > order.index(log.status)):
                    log.status = new  # never move backwards (webhooks can arrive out of order)
                log.status_updated_at = utcnow()
                updated += 1
            for msg in value.get("messages", []):
                sender = msg.get("from")
                prof = db.scalar(select(Profile).where(Profile.phone.ilike(f"%{(sender or '')[-10:]}")))
                if not prof:
                    continue
                key = f"inbound:{msg.get('id')}"
                if db.scalar(select(NotificationLog.id).where(NotificationLog.idempotency_key == key)):
                    continue
                db.add(NotificationLog(organization_id=prof.organization_id, recipient_id=prof.id, channel="whatsapp", direction="inbound",
                                       to_address=sender, message=(msg.get("text") or {}).get("body"), payload=msg, status="delivered",
                                       provider="whatsapp_cloud", provider_message_id=msg.get("id"), idempotency_key=key))
                inbound += 1
    db.commit()
    return {"ok": True, "status_updates": updated, "inbound": inbound}


@router.post("/api/integrations/whatsapp/test")
def wa_test(body: WhatsAppTestIn, p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    target = db.get(Profile, body.to_profile_id) if body.to_profile_id else p.profile
    if not target or target.organization_id != p.org_id:
        raise HTTPException(404, "Recipient not found")
    entry = queue_direct_whatsapp(db, p.org_id, target, body.message, idem=f"test:{uuid.uuid4()}")
    db.commit()
    db.refresh(entry)
    return ser.delivery(entry)


# ================================================================ automation
@router.get("/api/automation/rules")
def list_rules(p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER)), db: Session = Depends(get_db)):
    rows = {r.key: r for r in db.scalars(select(AutomationRule).where(AutomationRule.organization_id == p.org_id))}
    return [{"key": k, "name": n, "enabled": rows[k].enabled if k in rows else True,
             "last_run_at": rows[k].last_run_at.isoformat() if k in rows and rows[k].last_run_at else None,
             "last_result": rows[k].last_result if k in rows else None} for k, n in automation.RULES.items()]


@router.patch("/api/automation/rules/{key}")
def patch_rule(key: str, body: RulePatch, p: Principal = Depends(OWNER), db: Session = Depends(get_db)):
    if key not in automation.RULES:
        raise HTTPException(404, "Unknown rule")
    r = db.scalar(select(AutomationRule).where(AutomationRule.organization_id == p.org_id, AutomationRule.key == key))
    if not r:
        r = AutomationRule(organization_id=p.org_id, key=key, name=automation.RULES[key], config={})
        db.add(r)
    if body.enabled is not None:
        r.enabled = body.enabled
    if body.config is not None:
        r.config = body.config
    db.commit()
    return {"ok": True}


@router.post("/api/automation/run/{key}")
def run_rule(key: str, p: Principal = Depends(require_roles(Role.OWNER, Role.BRANCH_MANAGER)), db: Session = Depends(get_db)):
    if key not in automation.JOBS:
        raise HTTPException(404, "Unknown job")
    return automation.run_job(db, key, p.org_id)
