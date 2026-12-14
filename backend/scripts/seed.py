"""Seed realistic DEMO data. Development/demo only - refuses to run when APP_ENV=production.

Usage:
    DEMO_PASSWORD='choose-a-strong-pass' python -m scripts.seed [--reset]

All demo accounts (owner@ / manager@ / head@ / dancer@ / reception@danceflow.demo and generated staff)
share DEMO_PASSWORD, which is read from the environment and never stored in the repo.
"""
import argparse
import random
import secrets
import struct
import sys
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select, update

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import (  # noqa: E402
    AttendanceRecord, AutomationRule, BatchEnrollment, Branch, Client, Department, Event, EventAssignment, MediaFile, Membership,
    Notification, Organization, Payment, Profile, Project, ProjectMember, ProjectMilestone, Student, StudentBatch, Studio,
    StudioBooking, Task, TaskAssignment, TaskComment, TaskSubmission, UserBranchRole,
)
from app.services.automation import RULES  # noqa: E402
from app.services.progress import recompute_project_progress  # noqa: E402

TZ = ZoneInfo("Asia/Kolkata")
rnd = random.Random(42)

BRANCHES = [("Dombivli", "DOM"), ("Kalyan", "KAL"), ("Thane", "THN"), ("Navi Mumbai", "NVM"), ("Mumbai", "MUM"), ("Pune", "PUN"),
            ("Andheri", "AND")]
DEPTS = [("Wedding Choreography", "wedding_choreography"), ("Dance Shoots", "dance_shoots"),
         ("Movie and Entertainment Projects", "movie_entertainment"), ("Dance Classes", "dance_classes"),
         ("Studio Management", "studio_management"), ("Corporate Events", "corporate_events"),
         ("Live Performances", "live_performances"), ("Custom Projects", "custom_projects")]
FIRST = ["Rahul", "Priya", "Aarav", "Sneha", "Vikram", "Ananya", "Rohan", "Kavya", "Aditya", "Isha", "Karan", "Meera", "Siddharth",
         "Pooja", "Arjun", "Neha", "Yash", "Riya", "Omkar", "Tanvi", "Nikhil", "Shruti", "Varun", "Aditi", "Harsh", "Divya", "Manish",
         "Sakshi", "Pranav", "Ishita", "Kunal", "Nisha", "Saurabh", "Komal", "Tejas", "Bhavna", "Akash", "Swati", "Gaurav", "Payal"]
LAST = ["Patil", "Sharma", "Deshmukh", "Joshi", "Kulkarni", "Iyer", "Mehta", "Shah", "Nair", "Pawar", "Gupta", "Rane", "Kapoor",
        "Shinde", "Verma", "Bhosale", "Reddy", "Chavan", "Desai", "Malhotra"]
STYLES = ["Bollywood", "Hip Hop", "Contemporary", "Kathak", "Bharatanatyam", "Salsa", "Jazz Funk", "Freestyle"]


def phone() -> str:
    return "+91 9" + "".join(str(rnd.randint(0, 9)) for _ in range(9))


def name(i: int) -> str:
    return f"{FIRST[i % len(FIRST)]} {LAST[(i * 7) % len(LAST)]}"


def local(d: date, h: int, m: int = 0) -> datetime:
    return datetime.combine(d, time(h, m), tzinfo=TZ)


def sample_mp4() -> bytes:
    """Tiny structurally-valid MP4 header (ftyp + empty moov) used as a placeholder test file."""
    ftyp = b"ftypisom" + struct.pack(">I", 512) + b"isomiso2mp41"
    ftyp = struct.pack(">I", len(ftyp) + 4) + ftyp
    mvhd = struct.pack(">I", 108) + b"mvhd" + bytes(100)
    moov = struct.pack(">I", 8 + len(mvhd)) + b"moov" + mvhd
    return ftyp + moov


def reset(db) -> None:
    db.execute(update(Branch).values(manager_id=None))
    db.execute(update(Profile).values(department_id=None, primary_branch_id=None))
    db.commit()
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(delete(table))
    db.commit()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="wipe ALL data first (demo databases only)")
    args = ap.parse_args()
    if settings.is_production:
        sys.exit("Refusing to seed demo data with APP_ENV=production.")
    password = settings.DEMO_PASSWORD
    if not password or len(password) < 10:
        sys.exit("Set DEMO_PASSWORD (min 10 chars) in the environment before seeding.")
    if settings.is_sqlite:
        Base.metadata.create_all(engine)
    pw_hash = hash_password(password)
    db = SessionLocal()
    if db.scalar(select(Organization.id).where(Organization.slug == "danceflow-demo")):
        if not args.reset:
            sys.exit("Demo organisation already exists. Re-run with --reset to rebuild it.")
        reset(db)

    today = datetime.now(TZ).date()
    org = Organization(name="Piyush Academy (Demo)", slug="danceflow-demo", timezone="Asia/Kolkata", is_demo=True)
    db.add(org)
    db.flush()
    O = org.id

    def person(full, email, role, branch, title, dept=None, wa=False, phone_no=None):
        p = Profile(organization_id=O, auth_user_id=str(uuid.uuid4()), email=email, full_name=full, phone=phone_no or phone(), role=role,
                    job_title=title, primary_branch_id=branch.id if branch else None, department_id=dept.id if dept else None,
                    password_hash=pw_hash, whatsapp_opt_in=wa, skills=rnd.sample(STYLES, 2))
        db.add(p)
        db.flush()
        return p

    def ubr(p, branch, role, dept=None):
        db.add(UserBranchRole(organization_id=O, profile_id=p.id, branch_id=branch.id, role=role, department_id=dept.id if dept else None))

    # ---------------- branches, departments, studios
    branches, depts, studios = [], {}, {}
    for i, (bn, code) in enumerate(BRANCHES):
        b = Branch(organization_id=O, name=bn, code=code, city=bn if bn not in ("Andheri", "Mumbai") else "Mumbai",
                   address=f"{10 + i} Rhythm Plaza, {bn}", phone=phone(), email=f"{code.lower()}@danceflow.demo", opened_on=f"201{i + 2}-06-01")
        db.add(b)
        db.flush()
        branches.append(b)
        n_depts = 8 if i < 3 else 7
        for dn, cat in DEPTS[:n_depts]:
            d = Department(organization_id=O, branch_id=b.id, name=dn, category=cat, description=f"{dn} team at {bn}")
            db.add(d)
            depts[(b.name, cat)] = d
        studios[b.name] = []
        for sname, cap in (("Studio A", 40), ("Studio B", 25)):
            s = Studio(organization_id=O, branch_id=b.id, name=sname, capacity=cap, area_sqft=cap * 30.0, hourly_rate=Decimal(800 + cap * 10),
                       equipment=[{"name": "Mirror wall", "qty": 1, "condition": "good"}, {"name": "Sound system", "qty": 1, "condition": "good"},
                                  {"name": "Stage lights", "qty": 6, "condition": "fair"}],
                       maintenance_log=[{"date": (today - timedelta(days=40)).isoformat(), "note": "Floor polishing", "by": "Facilities"}])
            db.add(s)
            studios[b.name].append(s)
    db.flush()
    dom = branches[0]

    # ---------------- people
    # Piyush Sir (founder) and Kunali Ma'am (co-director, teaches classes) are both owners, so both receive every
    # owner-level update (approvals, daily summary, alerts). Set PIYUSH_PHONE / KUNALI_PHONE to receive WhatsApp.
    owner = person("Piyush Sir", "owner@danceflow.demo", "owner", dom, "Founder & Director", wa=True, phone_no=settings.PIYUSH_PHONE)
    kunali = person("Kunali Ma'am", "kunali@danceflow.demo", "owner", dom, "Co-Director & Dance Faculty", wa=True, phone_no=settings.KUNALI_PHONE)
    managers, receptionists, heads, employees = {}, {}, [], []
    idx = 1  # name(0) would collide with the demo dancer "Rahul Patil"
    for i, b in enumerate(branches):
        email = "manager@danceflow.demo" if i == 0 else f"manager.{b.code.lower()}@danceflow.demo"
        m = person(name(idx), email, "branch_manager", b, "Branch Manager", wa=True)
        idx += 1
        ubr(m, b, "branch_manager")
        b.manager_id = m.id
        managers[b.name] = m
        email = "reception@danceflow.demo" if i == 0 else f"reception.{b.code.lower()}@danceflow.demo"
        r = person(name(idx), email, "receptionist", b, "Front Desk Executive")
        idx += 1
        ubr(r, b, "receptionist")
        receptionists[b.name] = r
    head_specs = [(dom, "wedding_choreography", "head@danceflow.demo"), (dom, "dance_shoots", None), (dom, "dance_classes", None),
                  (branches[1], "wedding_choreography", None), (branches[2], "movie_entertainment", None), (branches[2], "corporate_events", None),
                  (branches[4], "movie_entertainment", None), (branches[5], "dance_classes", None)]
    for b, cat, email in head_specs:
        d = depts[(b.name, cat)]
        h = person(name(idx) if not email else "Priya Deshmukh", email or f"head.{b.code.lower()}.{cat.replace('_', '-')}@danceflow.demo",
                   "department_head", b, f"Head - {d.name}", dept=d, wa=bool(email))
        idx += 1
        ubr(h, b, "department_head", d)
        d.head_id = h.id
        heads.append(h)
    dancer = person("Rahul Patil", "dancer@danceflow.demo", "employee", dom, "Senior Choreographer", dept=depts[(dom.name, "wedding_choreography")], wa=True)
    ubr(dancer, dom, "employee")
    employees.append(dancer)
    titles = ["Choreographer", "Dancer", "Assistant Choreographer", "Dance Instructor", "Video Editor", "Performer"]
    for k in range(24):
        b = branches[k % 7]
        cats = [c for (bn, c) in depts if bn == b.name]
        cat = rnd.choice(cats)
        e = person(name(idx), f"staff{k + 1}.{b.code.lower()}@danceflow.demo", "employee", b, rnd.choice(titles), dept=depts[(b.name, cat)])
        idx += 1
        ubr(e, b, "employee")
        employees.append(e)
    db.flush()

    def staff_of(b):
        return [e for e in employees if e.primary_branch_id == b.id]

    # ---------------- clients & projects
    clients = {}
    for cn, comp in [("Rohit & Ananya Sharma", None), ("Nexa Motors", "Nexa Motors Pvt Ltd"), ("Silver Reel Films", "Silver Reel Films"),
                     ("Kapoor Family", None), ("TechNova Solutions", "TechNova Solutions"), ("Rhythm Records", "Rhythm Records"),
                     ("Mehta & Iyer Families", None), ("City Mall Events", "City Mall Pvt Ltd")]:
        c = Client(organization_id=O, name=cn, company=comp, phone=phone(), email=f"{cn.split()[0].lower()}@client.example")
        db.add(c)
        clients[cn] = c
    db.flush()
    project_specs = [
        ("Sharma Wedding Choreography", "wedding", dom, "wedding_choreography", "Rohit & Ananya Sharma", -20, 12, 350000, "active"),
        ("Corporate Dance Shoot - Nexa Motors", "dance_shoot", dom, "dance_shoots", "Nexa Motors", -10, 9, 420000, "active"),
        ("Movie Choreography Project - 'Taal Se Taal'", "movie", branches[2], "movie_entertainment", "Silver Reel Films", -35, 30, 1200000, "active"),
        ("Evening Dance Batch Showcase", "dance_classes", dom, "dance_classes", None, -25, 20, 80000, "active"),
        ("Studio Booking - Rhythm Records Music Video", "custom", branches[4], "studio_management", "Rhythm Records", -5, 6, 150000, "active"),
        ("Kapoor Sangeet Night", "wedding", branches[1], "wedding_choreography", "Kapoor Family", -15, 4, 280000, "active"),
        ("TechNova Annual Day Flash Mob", "corporate_event", branches[2], "corporate_events", "TechNova Solutions", -12, 15, 200000, "active"),
        ("Mehta-Iyer Destination Wedding", "wedding", branches[3], "wedding_choreography", "Mehta & Iyer Families", -30, -2, 500000, "active"),
        ("City Mall Diwali Performance", "corporate_event", branches[4], "corporate_events", "City Mall Events", -8, 18, 175000, "active"),
        ("Bollywood Web Series Song", "movie", branches[4], "movie_entertainment", "Silver Reel Films", -40, 25, 900000, "active"),
        ("Pune Summer Intensive", "dance_classes", branches[5], "dance_classes", None, -50, -10, 60000, "completed"),
        ("Andheri Live Fusion Concert", "custom", branches[6], "live_performances", None, -14, 22, 240000, "active"),
        ("Thane Kids Annual Recital", "dance_classes", branches[2], "dance_classes", None, -20, 35, 90000, "planning"),
        ("Navi Mumbai Corporate Workshop Series", "corporate_event", branches[3], "corporate_events", None, -6, 40, 130000, "active"),
        ("Kalyan Music Video Shoot", "dance_shoot", branches[1], "dance_shoots", "Rhythm Records", -18, 3, 160000, "active"),
        ("Dombivli Contemporary Showcase", "custom", dom, "live_performances", None, -9, 28, 70000, "active"),
    ]
    task_names = {
        "wedding": ["Client brief & song selection", "Couple entry choreography", "Family performance - Sangeet", "Bridesmaids medley",
                    "Rehearsal 1 - full run", "Final rehearsal", "Costume & props coordination", "Stage blocking"],
        "dance_shoot": ["Concept & moodboard", "Location recce", "Choreography draft", "Dancer casting", "Shoot-day rehearsal",
                        "Shoot execution", "Edit review"],
        "movie": ["Script/song breakdown", "Choreography for hook step", "Lead actor training", "Background dancer rehearsal",
                  "On-set choreography", "Retakes & pickups", "Final song approval", "Promo reel"],
        "dance_classes": ["Curriculum plan", "Showcase choreography", "Student rehearsal week 1", "Student rehearsal week 2",
                          "Parent communication", "Showcase run-through"],
        "corporate_event": ["Client requirements call", "Employee group choreography", "Rehearsal at office", "Sound & stage check",
                            "Event day coordination", "Post-event feedback"],
        "custom": ["Planning", "Choreography", "Rehearsals", "Technical setup", "Performance", "Wrap-up report"],
    }
    projects, all_tasks = [], []
    for title, cat, b, dcat, cname, s_off, d_off, budget, status in project_specs:
        dept = depts[(b.name, dcat)]
        mgr = dept.head_id or managers[b.name].id
        x = Project(organization_id=O, title=title, category=cat, branch_id=b.id, department_id=dept.id,
                    client_id=clients[cname].id if cname else None, manager_id=mgr, created_by=owner.id,
                    start_date=today + timedelta(days=s_off), end_date=today + timedelta(days=d_off + 2),
                    deadline=today + timedelta(days=d_off), budget=Decimal(budget), status=status,
                    description=f"{title} handled by the {dept.name} team at {b.name}.")
        db.add(x)
        db.flush()
        team = staff_of(b)
        if b is dom and cat == "wedding":
            team = [dancer] + [e for e in team if e is not dancer]
        team = team[:4] if team else employees[:3]
        db.add(ProjectMember(organization_id=O, project_id=x.id, profile_id=mgr, role="manager"))
        for e in team:
            if e.id != mgr:
                db.add(ProjectMember(organization_id=O, project_id=x.id, profile_id=e.id))
        for k, ms in enumerate(["Kick-off", "Mid review", "Final delivery"]):
            span = (x.deadline - x.start_date).days
            due = x.start_date + timedelta(days=int(span * (k + 1) / 3))
            db.add(ProjectMilestone(organization_id=O, project_id=x.id, title=ms, due_date=due, status="done" if due < today else "pending"))
        names = task_names[cat]
        span = max((x.deadline - x.start_date).days, 1)
        for k, tn in enumerate(names):
            due_day = x.start_date + timedelta(days=int(span * (k + 1) / len(names)))
            assignee = team[k % len(team)]
            dl = local(due_day, 18)
            if status == "completed" or due_day < today - timedelta(days=3):
                st, pct = ("approved", 100) if rnd.random() < 0.8 else ("overdue", rnd.choice([40, 60]))
            elif due_day < today:
                st, pct = rnd.choice([("overdue", 50), ("submitted", 80), ("approved", 100)])
            elif due_day <= today + timedelta(days=7):
                st, pct = rnd.choice([("in_progress", 30), ("in_progress", 60), ("not_started", 0), ("submitted", 75)])
            else:
                st, pct = ("not_started", 0)
            if title.startswith("Sharma") and tn == "Final rehearsal":
                assignee, st, pct, dl = dancer, "in_progress", 50, local(today + timedelta(days=2), 19)
            t = Task(organization_id=O, title=tn, description=f"{tn} for {title}.", project_id=x.id, branch_id=b.id, department_id=dept.id,
                     assignee_id=assignee.id, manager_id=mgr, created_by=mgr, priority=rnd.choice(["low", "medium", "medium", "high", "critical"]),
                     status=st, start_date=x.start_date, deadline=dl, completion_pct=pct,
                     approved_pct=pct if st == "approved" else (min(pct, 50) if st in ("submitted", "overdue") else 0),
                     weight=rnd.choice([1, 1, 2, 3]),
                     history=[{"at": local(x.start_date, 10).isoformat(), "by": "System (seed)", "action": "created", "detail": None}])
            db.add(t)
            db.flush()
            db.add(TaskAssignment(organization_id=O, task_id=t.id, profile_id=assignee.id, assigned_by=mgr))
            all_tasks.append(t)
        projects.append(x)
    db.flush()

    # ---------------- submissions (+ video metadata and a placeholder MP4 test file)
    media_root = Path(settings.LOCAL_MEDIA_DIR)
    subs = 0
    for t in all_tasks:
        if t.status not in ("submitted", "approved", "overdue") or subs >= 40:
            continue
        reviewer = t.manager_id
        approved = t.status == "approved"
        wd = (t.deadline.astimezone(TZ).date() - timedelta(days=1))
        if wd > today:
            wd = today
        s = TaskSubmission(organization_id=O, task_id=t.id, project_id=t.project_id, branch_id=t.branch_id, department_id=t.department_id,
                           submitted_by=t.assignee_id, work_date=wd, completion_pct=t.completion_pct,
                           work_done=f"Worked on {t.title.lower()}: practised sequences, refined transitions and recorded a run-through.",
                           pending_activities=None if approved else "Polish formations and final run",
                           blockers=rnd.choice([None, None, "Studio B unavailable on Tuesday", "Waiting for final song edit"]),
                           status="approved" if approved else "submitted", reviewer_id=reviewer if approved else None,
                           review_note="Great energy, approved." if approved else None,
                           reviewed_at=local(wd, 21) if approved else None)
        db.add(s)
        db.flush()
        if subs % 2 == 0:
            path = f"{O}/video/{uuid.uuid4().hex}/rehearsal_{subs + 1}.mp4"
            full = media_root / path
            full.parent.mkdir(parents=True, exist_ok=True)
            data = sample_mp4()
            full.write_bytes(data)
            db.add(MediaFile(organization_id=O, uploaded_by=t.assignee_id, bucket=settings.STORAGE_BUCKET, storage_path=path,
                             storage_backend="local", file_name=f"rehearsal_{subs + 1}.mp4", mime_type="video/mp4", size_bytes=len(data),
                             kind="video", status="uploaded", uploaded_at=local(wd, 20), project_id=t.project_id, task_id=t.id,
                             submission_id=s.id))
        subs += 1
    for x in projects:
        recompute_project_progress(db, x.id)
    for t in all_tasks[:30:3]:
        db.add(TaskComment(organization_id=O, task_id=t.id, author_id=t.manager_id, body="Please share a rehearsal clip before the review."))

    # ---------------- events (past week -> next 3 weeks) with studio bookings
    cats = ["wedding", "wedding_rehearsal", "dance_shoot", "movie_choreography", "corporate_event", "live_performance", "studio_booking", "custom"]
    ev_n = 0

    def add_event(title, cat, b, day, h, dur, proj=None, studio=None, people=(), venue=None, status="scheduled", priority="medium"):
        nonlocal ev_n
        ev_n += 1
        start = local(day, h)
        e = Event(organization_id=O, code=f"EVT-{ev_n:05d}", title=title, category=cat, branch_id=b.id,
                  department_id=proj.department_id if proj else None, project_id=proj.id if proj else None,
                  client_name=(proj.client.name if proj and proj.client else None) if proj else None,
                  studio_id=studio.id if studio else None, venue=venue or (f"{studio.name}, {b.name}" if studio else f"{b.name} venue"),
                  start_at=start, end_at=start + timedelta(hours=dur), priority=priority, status=status,
                  budget=Decimal(rnd.choice([0, 15000, 40000, 75000])), created_by=owner.id, description=f"{title} ({b.name})")
        db.add(e)
        db.flush()
        for p in people:
            db.add(EventAssignment(organization_id=O, event_id=e.id, profile_id=p.id))
        if studio:
            db.add(StudioBooking(organization_id=O, studio_id=studio.id, branch_id=b.id, event_id=e.id, booked_by=owner.id, title=title,
                                 booking_type="event", start_at=e.start_at, end_at=e.end_at))
        return e

    sharma = projects[0]
    add_event("Sharma Wedding - Rehearsal", "wedding_rehearsal", dom, today, 11, 2, sharma, studios[dom.name][0], [dancer], priority="high",
              status="confirmed")
    add_event("Nexa Motors Shoot - Day 1", "dance_shoot", dom, today, 15, 4, projects[1], None, staff_of(dom)[1:3], venue="Film City Stage 4")
    add_event("Sharma Wedding - Sangeet Night", "wedding", dom, today + timedelta(days=12), 19, 5, sharma, None, [dancer], venue="Royal Palms Banquet",
              priority="critical")
    slot_hours = [10, 13, 16, 19]
    for k in range(44):
        b = branches[k % 7]
        day = today + timedelta(days=rnd.randint(-7, 21))
        proj = rnd.choice([x for x in projects if x.branch_id == b.id] or [None])
        studio = studios[b.name][k % 2] if k % 3 else None
        team = staff_of(b)[k % 2:k % 2 + 2]
        add_event(f"{rnd.choice(['Rehearsal', 'Client meeting', 'Performance', 'Shoot', 'Workshop'])} - {proj.title if proj else b.name}",
                  rnd.choice(cats), b, day, slot_hours[(k // 7) % 4], 2, proj, studio, team,
                  status="completed" if day < today else rnd.choice(["scheduled", "confirmed"]))
    db.flush()

    # ---------------- batches, students, memberships, payments, 30 days attendance
    batch_specs = [("Morning Bollywood", "Bollywood", time(7, 0), time(8, 30), [0, 2, 4]),
                   ("Kids Hip Hop", "Hip Hop", time(16, 0), time(17, 0), [1, 3, 5]),
                   ("Evening Contemporary", "Contemporary", time(18, 30), time(20, 0), [0, 1, 2, 3, 4])]
    st_i = 0
    for b in branches:
        instr = staff_of(b) or employees
        batches = []
        for k, (bn, style, s, e, days) in enumerate(batch_specs):
            bt = StudentBatch(organization_id=O, branch_id=b.id, name=bn, dance_style=style, level=["Beginner", "Kids", "Intermediate"][k],
                              instructor_id=instr[k % len(instr)].id, studio_id=studios[b.name][k % 2].id, class_days=days,
                              start_time=s, end_time=e, capacity=30)
            db.add(bt)
            batches.append(bt)
        db.flush()
        for _ in range(16):
            st_i += 1
            minor = rnd.random() < 0.35
            dob = today - timedelta(days=rnd.randint(8, 16) * 365 if minor else rnd.randint(18, 40) * 365)
            joined = today - timedelta(days=rnd.randint(35, 400))
            stu = Student(organization_id=O, branch_id=b.id, full_name=name(st_i + 50), phone=None if minor else phone(),
                          email=None if minor else f"student{st_i}@mail.example", date_of_birth=dob,
                          parent_name=f"{LAST[st_i % len(LAST)]} (parent)" if minor else None, parent_phone=phone() if minor else None,
                          qr_token=secrets.token_urlsafe(18), joined_on=joined, created_by=receptionists[b.name].id)
            db.add(stu)
            db.flush()
            bt = batches[1] if minor else rnd.choice([batches[0], batches[2]])
            db.add(BatchEnrollment(organization_id=O, batch_id=bt.id, student_id=stu.id, enrolled_on=joined))
            reliability = rnd.choice([0.95, 0.9, 0.85, 0.75, 0.5])
            for d in range(30, 0, -1):
                day = today - timedelta(days=d)
                if day.weekday() not in bt.class_days:
                    continue
                r = rnd.random()
                status = "present" if r < reliability * 0.85 else "late" if r < reliability else "absent"
                chk = local(day, bt.start_time.hour, bt.start_time.minute + (rnd.randint(0, 5) if status == "present" else 0)) \
                    + timedelta(minutes=15 if status == "late" else 0)
                db.add(AttendanceRecord(organization_id=O, branch_id=b.id, batch_id=bt.id, student_id=stu.id, session_date=day, status=status,
                                        source="qr" if status != "absent" else "auto_reconcile", check_in_at=chk if status != "absent" else None,
                                        recorded_by=receptionists[b.name].id if status != "absent" else None))
            fee = Decimal(rnd.choice([2500, 3000, 3500]))
            mstart = today - timedelta(days=rnd.randint(5, 80))
            months = rnd.choice([1, 3])
            mend = mstart + timedelta(days=30 * months - 1)
            m = Membership(organization_id=O, student_id=stu.id, branch_id=b.id, plan_name=f"{months}-month {bt.dance_style}",
                           start_date=mstart, end_date=mend, fee_amount=fee * months, status="active" if mend >= today else "expired")
            db.add(m)
            db.flush()
            paid = rnd.random() < 0.85
            db.add(Payment(organization_id=O, branch_id=b.id, student_id=stu.id, membership_id=m.id, amount=fee * months,
                           paid_on=mstart if paid else None, due_on=mstart, method=rnd.choice(["upi", "cash", "card"]) if paid else None,
                           status="paid" if paid else "pending", recorded_by=receptionists[b.name].id))
        for mo in range(3):
            d = (today.replace(day=1) - timedelta(days=30 * mo)).replace(day=5)
            db.add(Payment(organization_id=O, branch_id=b.id, direction="expense", category="rent", amount=Decimal(60000 + 5000 * (b.name == "Mumbai")),
                           paid_on=d, method="bank", status="paid", recorded_by=owner.id))
            db.add(Payment(organization_id=O, branch_id=b.id, direction="expense", category="salaries", amount=Decimal(180000),
                           paid_on=d.replace(day=1), method="bank", status="paid", recorded_by=owner.id))
            db.add(Payment(organization_id=O, branch_id=b.id, direction="income", category="project_revenue",
                           amount=Decimal(rnd.choice([120000, 200000, 260000])), paid_on=d.replace(day=15), method="bank", status="paid",
                           recorded_by=owner.id))

    for key, nm in RULES.items():
        db.add(AutomationRule(organization_id=O, key=key, name=nm, enabled=True, config={}))
    for who in (owner, kunali):
        db.add(Notification(organization_id=O, recipient_id=who.id, type="daily_summary", title="Welcome to Piyush Academy (demo)",
                            body="This organisation contains generated demo data. Integrations without credentials run in SIMULATOR mode.",
                            idempotency_key=f"welcome:{who.id}", link="/dashboard"))
    db.commit()
    counts = {
        "branches": len(branches), "departments": len(depts), "employees": db.query(Profile).count(), "students": db.query(Student).count(),
        "projects": len(projects), "tasks": len(all_tasks), "events": db.query(Event).count(), "submissions": db.query(TaskSubmission).count(),
        "attendance_records": db.query(AttendanceRecord).count(),
    }
    print("Seeded demo organisation:", counts)
    print("Demo logins: owner@ (Piyush Sir) / kunali@ (Kunali Ma'am) / manager@ / head@ / dancer@ / reception@danceflow.demo  (password = $DEMO_PASSWORD)")


if __name__ == "__main__":
    main()
