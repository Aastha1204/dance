"""AI Operations Assistant.

* LLM mode (ANTHROPIC_API_KEY set): Claude answers via a tool-calling loop over app/services/ai/tools.py.
* Offline mode: a deterministic intent router calls the same tools and formats the results.

Either way the answer is built only from tool output, i.e. from database rows the user may see.
Write tools are never executed by the model: they become pending actions the user must confirm.
"""
import json
import logging
import re
import time
import uuid
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utcnow
from app.core.permissions import Principal
from app.models import AIInteractionLog
from app.services.ai.tools import TOOLS, run_tool
from app.services.timeutil import local_now, org_tz

log = logging.getLogger("danceflow.ai")

SYSTEM_PROMPT = """You are the Operations Assistant for Piyush Academy (Piyush Dance Classes), a multi-branch dance academy run by Piyush Sir and Kunali Ma'am.
You answer questions about branches, employees, projects, tasks, events, submissions, students and attendance.

Rules:
- Use the provided tools to fetch data before answering any factual question. Never guess or invent numbers, names, dates or statuses.
- If the tools return no data or an error, say so plainly. Do not fill gaps with assumptions.
- You only see data the current user is authorised to see; if they ask about something outside it, explain that it is not accessible to them.
- `send_task_reminder` is a write action. Only call it when the user explicitly asks to send a reminder; it will be shown to them for confirmation and is NOT executed automatically.
- Be concise and operational: lead with the direct answer, then a short bulleted breakdown. Use the organisation's local times.
"""


def _context(db: Session, p: Principal) -> str:
    tz = org_tz(db, p.org_id)
    now = local_now(tz)
    scope = "all branches" if p.effective_branch_ids() is None else f"{len(p.effective_branch_ids() or [])} branch(es)"
    return (f"Current user: {p.profile.full_name} (role: {p.role.value}). Data scope: {scope}. "
            f"Now: {now:%A %d %B %Y %H:%M} ({tz.key}). Today is {now.date().isoformat()}.")


def _json(data) -> str:
    return json.dumps(data, default=str)[:60000]


# ---------------------------------------------------------------- LLM mode
def _ask_llm(db: Session, p: Principal, question: str, history: list[dict], record: dict) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    tools = [t.schema() for t in TOOLS.values()]
    messages: list[dict] = [*history[-10:], {"role": "user", "content": question}]
    system = SYSTEM_PROMPT + "\n" + _context(db, p)
    for _ in range(settings.AI_MAX_TOOL_ROUNDS):
        resp = client.beta.messages.create(
            model=settings.AI_MODEL,
            max_tokens=16000,
            system=system,
            tools=tools,
            messages=messages,
            output_config={"effort": settings.AI_EFFORT},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        record["model"] = resp.model
        if resp.stop_reason == "refusal":
            return "I can't help with that request."
        messages.append({"role": "assistant", "content": resp.content})
        uses = [b for b in resp.content if b.type == "tool_use"]
        if resp.stop_reason != "tool_use" or not uses:
            return "".join(b.text for b in resp.content if b.type == "text").strip() or "No answer was produced."
        results = []
        for u in uses:
            tool = TOOLS.get(u.name)
            if tool and tool.sensitive:
                action = {"id": uuid.uuid4().hex[:12], "tool": u.name, "args": u.input, "status": "pending_confirmation"}
                record["pending_actions"].append(action)
                out = {"status": "pending_confirmation", "note": "Not executed. The user has been shown a confirmation button."}
            else:
                out = run_tool(db, p, u.name, u.input)
                record["tool_calls"].append({"tool": u.name, "args": u.input, "ok": "error" not in out})
            results.append({"type": "tool_result", "tool_use_id": u.id, "content": _json(out), "is_error": "error" in out})
        messages.append({"role": "user", "content": results})
    return "I needed more steps than allowed to answer this. Please narrow the question."


# ---------------------------------------------------------------- offline mode
def _parse_day(q: str, today: date) -> date | None:
    if "yesterday" in q:
        return today - timedelta(days=1)
    if "tomorrow" in q:
        return today + timedelta(days=1)
    m = re.search(r"(\d{4}-\d{2}-\d{2})", q)
    return date.fromisoformat(m.group(1)) if m else None


def _branch_in(q: str, db: Session, p: Principal) -> str | None:
    from sqlalchemy import select

    from app.models import Branch
    names = db.scalars(select(Branch.name).where(Branch.organization_id == p.org_id, Branch.deleted_at.is_(None))).all()
    for n in sorted(names, key=len, reverse=True):
        if n.lower() in q:
            return n
    return None


def _route(db: Session, p: Principal, q: str) -> list[tuple[str, dict]]:
    q = q.lower()
    today = local_now(org_tz(db, p.org_id)).date()
    day = _parse_day(q, today)
    branch = _branch_in(q, db, p)
    calls: list[tuple[str, dict]] = []
    if "summary" in q or "happening" in q or "overview" in q:
        calls += [("get_today_events", {}), ("get_branch_performance", {}), ("get_pending_approvals", {})]
    if "absent" in q:
        if any(w in q for w in ("week", "month")):
            start = today - timedelta(days=7 if "week" in q else 30)
            calls.append(("get_attendance_summary", {"start_date": start.isoformat(), "end_date": today.isoformat()}))
        else:
            part = next((x for x in ("morning", "afternoon", "evening") if x in q), None)
            calls.append(("get_absent_students", {"date": day.isoformat() if day else None, "part_of_day": part}))
    elif "low attendance" in q:
        calls.append(("get_low_attendance_students", {}))
    elif "attendance" in q or "present" in q:
        if "last month" in q:
            first = today.replace(day=1)
            prev_end = first - timedelta(days=1)
            calls.append(("get_attendance_summary", {"start_date": prev_end.replace(day=1).isoformat(), "end_date": prev_end.isoformat()}))
        elif "week" in q:
            calls.append(("get_attendance_summary", {"start_date": (today - timedelta(days=6)).isoformat(), "end_date": today.isoformat()}))
        else:
            d = (day or today).isoformat()
            calls.append(("get_attendance_summary", {"start_date": d, "end_date": d, "branch_name": branch}))
    if "membership" in q or "expir" in q:
        calls.append(("get_expiring_memberships", {}))
    if "overdue" in q:
        calls.append(("get_overdue_tasks", {}))
    if "pending task" in q or ("most pending" in q) or ("pending" in q and "task" in q):
        calls.append(("get_pending_tasks", {"branch_name": branch}))
    if "approval" in q or "review" in q or ("video" in q and "pending" in q):
        calls.append(("get_pending_approvals", {"video_only": "video" in q}))
    if "submit" in q or "submission" in q or "update" in q:
        calls.append(("get_employee_submissions", {"date": day.isoformat() if day else None}))
    if "deadline" in q or "due" in q:
        calls.append(("get_upcoming_deadlines", {}))
    if "project" in q or "delayed" in q or "progress" in q:
        cat = next((c for k, c in (("wedding", "wedding"), ("shoot", "dance_shoot"), ("movie", "movie"), ("corporate", "corporate_event"))
                    if k in q), None)
        calls.append(("get_project_progress", {"category": cat, "delayed_only": "delay" in q}))
    if "event" in q or "today" in q and not calls:
        calls.append(("get_today_events", {"date": day.isoformat() if day else None}))
    if "branch" in q and not any(c[0] == "get_branch_performance" for c in calls):
        calls.append(("get_branch_performance", {}))
    seen, out = set(), []
    for c in calls:
        key = (c[0], json.dumps(c[1], sort_keys=True))
        if key not in seen:
            seen.add(key)
            out.append((c[0], {k: v for k, v in c[1].items() if v is not None}))
    return out


def _fmt(name: str, d: dict, q: str) -> str:
    if "error" in d:
        return f"**{name}** - could not load data: {d['error']}"
    if name == "get_branch_performance":
        b = d["branches"]
        if not b:
            return "No branches are visible to you."
        top = max(b, key=lambda x: x["pending_tasks"])
        lines = [f"**Branch performance** - most pending tasks: **{top['branch']}** ({top['pending_tasks']})."]
        for x in sorted(b, key=lambda x: -x["pending_tasks"]):
            att = f"{x['attendance_pct']}%" if x["attendance_pct"] is not None else "n/a"
            lines.append(f"- {x['branch']}: {x['pending_tasks']} pending, {x['overdue_tasks']} overdue, {x['completed_tasks']} completed, "
                         f"{x['active_projects']} active projects, attendance {att} - *{x['status'].replace('_', ' ')}*")
        return "\n".join(lines)
    if name == "get_today_events":
        if not d["events"]:
            return "**Events:** none scheduled for that day."
        return "\n".join([f"**{d['count']} event(s)** scheduled:"] + [
            f"- {e['local_time']} {e['title']} ({e['category'].replace('_', ' ')}) - {e['branch']}" for e in d["events"][:20]])
    if name in ("get_pending_tasks", "get_overdue_tasks"):
        label = "Overdue tasks" if "overdue" in name else "Pending tasks"
        lines = [f"**{label}: {d['total']}**"]
        if d.get("by_branch"):
            lines.append("By branch: " + ", ".join(f"{x['branch']} {x['pending']}" for x in d["by_branch"]))
        for t in d["tasks"][:10]:
            extra = f", {t['days_overdue']}d overdue" if "days_overdue" in t else ""
            lines.append(f"- {t['title']} - {t['assignee'] or 'unassigned'} ({t['branch']}{extra})")
        return "\n".join(lines)
    if name == "get_employee_submissions":
        lines = [f"**Submissions on {d['date']}: {len(d['submissions'])}**"]
        for s in d["submissions"][:10]:
            lines.append(f"- {s['employee']}: {s['task']} - {s['completion_pct']}% ({s['status']}){' - video' if s['has_video'] else ''}")
        if d["not_submitted"]:
            lines.append("**Not submitted:** " + ", ".join(f"{m['employee']} ({m['open_tasks']} open)" for m in d["not_submitted"][:15]))
        return "\n".join(lines)
    if name == "get_attendance_summary":
        if not d["records"]:
            return f"**Attendance {d['from']} to {d['to']}:** no attendance records."
        lines = [f"**Attendance {d['from']} to {d['to']}:** {d['attendance_pct']}% - present {d['present']}, late {d['late']}, absent {d['absent']}."]
        for b in d["by_branch"]:
            lines.append(f"- {b['branch']}: {b['attendance_pct']}% ({b['records']} records)")
        return "\n".join(lines)
    if name == "get_absent_students":
        if not d["students"]:
            return f"**Absent on {d['date']}:** no absences recorded (absences are only marked after a batch's attendance window closes)."
        return "\n".join([f"**{d['count']} absent on {d['date']}:**"] + [f"- {s['student']} - {s['batch']} ({s['batch_time']})" for s in d["students"][:25]])
    if name == "get_low_attendance_students":
        if not d["students"]:
            return f"No students below {d['threshold_pct']}% over the last {d['days']} days."
        return "\n".join([f"**{d['count']} students below {d['threshold_pct']}%** (last {d['days']} days):"] +
                         [f"- {s['student']} ({s['branch']}): {s['attendance_pct']}% of {s['sessions']}" for s in d["students"][:20]])
    if name == "get_expiring_memberships":
        if not d["memberships"]:
            return f"No memberships expire in the next {d['days']} days."
        return "\n".join([f"**{d['count']} memberships expiring within {d['days']} days:**"] +
                         [f"- {m['student']} - {m['plan']} ends {m['end_date']} ({m['days_left']}d)" for m in d["memberships"][:20]])
    if name == "get_pending_approvals":
        if not d["submissions"]:
            return "**Pending approvals:** none."
        return "\n".join([f"**{d['total']} submission(s) awaiting review:**"] +
                         [f"- {s['employee']}: {s['task']} - {s['completion_pct']}%{' (video)' if s['has_video'] else ''}" for s in d["submissions"][:15]])
    if name == "get_upcoming_deadlines":
        lines = [f"**Deadlines in the next {d['window_days']} days:** {len(d['tasks'])} task(s), {len(d['projects'])} project(s)."]
        lines += [f"- {t['deadline'][:10]} {t['title']} - {t['assignee'] or 'unassigned'}" for t in d["tasks"][:10]]
        if d["critical_projects"]:
            lines.append("**Critical projects:** " + ", ".join(f"{x['title']} ({x['progress']}%)" for x in d["critical_projects"]))
        return "\n".join(lines)
    if name == "get_project_progress":
        if not d["projects"]:
            return "No matching projects."
        lines = [f"**{d['count']} project(s):**"]
        lines += [f"- {x['title']} ({x['branch']}): {x['progress']}%, deadline {x['deadline']}{' - **DELAYED**' if x['delayed'] else ''}"
                  for x in d["projects"][:15]]
        return "\n".join(lines)
    return _json(d)[:1500]


def _ask_offline(db: Session, p: Principal, question: str, record: dict) -> str:
    calls = _route(db, p, question)
    if not calls:
        return ("I can answer questions about branch performance, today's events, pending/overdue tasks, submissions, approvals, "
                "deadlines, project progress, attendance, absences and memberships. Try: *Which branch has the most pending tasks?*")
    parts = []
    for name, args in calls[:4]:
        out = run_tool(db, p, name, args)
        record["tool_calls"].append({"tool": name, "args": args, "ok": "error" not in out})
        parts.append(_fmt(name, out, question))
    return "\n\n".join(parts)


def ask(db: Session, p: Principal, question: str, history: list[dict] | None = None) -> dict:
    record = {"tool_calls": [], "pending_actions": [], "model": None}
    started = time.perf_counter()
    mode = "llm" if settings.ANTHROPIC_API_KEY else "offline"
    error = None
    try:
        answer = _ask_llm(db, p, question, history or [], record) if mode == "llm" else _ask_offline(db, p, question, record)
    except Exception as exc:  # LLM outage -> fall back to deterministic engine, never fabricate
        log.exception("AI assistant failed")
        error = str(exc)[:500]
        mode = "offline"
        record["tool_calls"] = []
        answer = "_The language model is unavailable, so this answer comes from the built-in query engine._\n\n" + _ask_offline(db, p, question, record)
    entry = AIInteractionLog(organization_id=p.org_id, profile_id=p.id, question=question[:4000], answer=answer, mode=mode,
                             model=record["model"], tool_calls=record["tool_calls"] + [{"pending": a} for a in record["pending_actions"]],
                             latency_ms=int((time.perf_counter() - started) * 1000), error=error, created_at=utcnow())
    db.add(entry)
    db.commit()
    return {"interaction_id": str(entry.id), "answer": answer, "mode": mode, "model": record["model"],
            "tool_calls": record["tool_calls"], "pending_actions": record["pending_actions"]}


def confirm_action(db: Session, p: Principal, interaction_id: uuid.UUID, action_id: str) -> dict:
    entry = db.get(AIInteractionLog, interaction_id)
    if not entry or entry.profile_id != p.id:
        return {"error": "Interaction not found"}
    calls = list(entry.tool_calls or [])
    for i, c in enumerate(calls):
        a = c.get("pending")
        if a and a["id"] == action_id:
            if a["status"] != "pending_confirmation":
                return {"error": f"Action already {a['status']}"}
            result = run_tool(db, p, a["tool"], a["args"])
            calls[i] = {"pending": {**a, "status": "failed" if "error" in result else "executed", "result": result}}
            entry.tool_calls = calls
            db.commit()
            return result
    return {"error": "Action not found"}
