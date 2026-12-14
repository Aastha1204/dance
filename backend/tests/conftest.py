import os
import sys
from datetime import time
from pathlib import Path

os.environ.update({"APP_ENV": "test", "DATABASE_URL": "sqlite:///./_test.db", "REDIS_URL": "", "JWT_SECRET": "test-secret-" + "x" * 32,
                   "LOCAL_MEDIA_DIR": "./_test_media", "WHATSAPP_ACCESS_TOKEN": "", "ANTHROPIC_API_KEY": "", "AUTH_PROVIDER": "local",
                   "WHATSAPP_APP_SECRET": "whsecret", "WHATSAPP_VERIFY_TOKEN": "verify-me"})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uuid  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    BatchEnrollment, Branch, Department, Organization, Profile, Student, StudentBatch, Studio, UserBranchRole,
)

PW = "Test-Password-123"


@pytest.fixture()
def world():
    """Fresh database with 2 branches, one of each role, a studio, a batch and two students."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    org = Organization(name="Test Org", slug=f"t-{uuid.uuid4().hex[:6]}", timezone="Asia/Kolkata")
    other_org = Organization(name="Other Org", slug=f"o-{uuid.uuid4().hex[:6]}", timezone="Asia/Kolkata")
    db.add_all([org, other_org])
    db.flush()
    b1 = Branch(organization_id=org.id, name="Dombivli", code="DOM")
    b2 = Branch(organization_id=org.id, name="Pune", code="PUN")
    bx = Branch(organization_id=other_org.id, name="Elsewhere", code="ELS")
    db.add_all([b1, b2, bx])
    db.flush()
    d1 = Department(organization_id=org.id, branch_id=b1.id, name="Wedding Choreography", category="wedding_choreography")
    d2 = Department(organization_id=org.id, branch_id=b1.id, name="Dance Shoots", category="dance_shoots")
    db.add_all([d1, d2])
    db.flush()
    pw = hash_password(PW)

    def person(email, role, branch, dept=None, org_id=org.id):
        p = Profile(organization_id=org_id, auth_user_id=str(uuid.uuid4()), email=email, full_name=email.split("@")[0].title(),
                    role=role, primary_branch_id=branch.id, department_id=dept.id if dept else None, password_hash=pw,
                    phone="+91 9876543210", whatsapp_opt_in=True)
        db.add(p)
        db.flush()
        db.add(UserBranchRole(organization_id=org_id, profile_id=p.id, branch_id=branch.id, role=role,
                              department_id=dept.id if dept and role == "department_head" else None))
        return p

    people = {
        "owner": person("owner@t.io", "owner", b1),
        "manager": person("manager@t.io", "branch_manager", b1),
        "manager2": person("manager2@t.io", "branch_manager", b2),
        "head": person("head@t.io", "department_head", b1, d1),
        "dancer": person("dancer@t.io", "employee", b1, d1),
        "dancer2": person("dancer2@t.io", "employee", b1, d1),
        "reception": person("reception@t.io", "receptionist", b1),
        "outsider": person("owner@other.io", "owner", bx, org_id=other_org.id),
    }
    d1.head_id = people["head"].id
    studio = Studio(organization_id=org.id, branch_id=b1.id, name="Studio A", capacity=30)
    db.add(studio)
    db.flush()
    batch = StudentBatch(organization_id=org.id, branch_id=b1.id, name="Evening Contemporary", dance_style="Contemporary",
                         class_days=[0, 1, 2, 3, 4, 5, 6], start_time=time(18, 0), end_time=time(19, 30), capacity=20, grace_minutes=15)
    db.add(batch)
    db.flush()
    from datetime import date
    students = []
    for i in range(2):
        s = Student(organization_id=org.id, branch_id=b1.id, full_name=f"Student {i}", phone="+91 9000000000", qr_token=f"qr-token-{i}-abcdef")
        db.add(s)
        db.flush()
        db.add(BatchEnrollment(organization_id=org.id, batch_id=batch.id, student_id=s.id, enrolled_on=date(2020, 1, 1)))
        students.append(s)
    db.commit()
    ids = {"org": org.id, "b1": b1.id, "b2": b2.id, "bx": bx.id, "d1": d1.id, "d2": d2.id, "studio": studio.id, "batch": batch.id,
           "students": [s.id for s in students], **{k: v.id for k, v in people.items()}}
    db.close()
    yield {k: (str(v) if isinstance(v, uuid.UUID) else [str(x) for x in v] if isinstance(v, list) else v) for k, v in ids.items()}
    engine.dispose()


@pytest.fixture()
def client():
    return TestClient(app)


def login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text
    client.cookies.clear()  # tests authenticate explicitly via the Bearer header
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def as_(client, world):
    cache = {}

    def _h(role):
        email = {"outsider": "owner@other.io"}.get(role, f"{role}@t.io")
        if role not in cache:
            cache[role] = login(client, email)
        return cache[role]
    return _h
