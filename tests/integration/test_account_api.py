"""Profile editing, data export, and account deletion (incl. cascade + ownership isolation)."""
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
from fastapi.testclient import TestClient  # noqa: E402

try:
    from app.db.session import database_is_reachable
    _DB_UP = database_is_reachable()
except Exception:
    _DB_UP = False
pytestmark = pytest.mark.skipif(not _DB_UP, reason="No reachable test database (set DATABASE_URL)")

from app.db.models.application import Application  # noqa: E402
from app.db.models.chat import ChatThread  # noqa: E402
from app.db.models.job import Job  # noqa: E402
from app.db.models.user import User  # noqa: E402
from app.db.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)
PW = "StrongPass1"


@pytest.fixture(autouse=True, scope="module")
def _schema():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def _signup(role, name, **extra):
    email = f"{role.lower()}-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": PW, "role": role, "full_name": name, **extra})
    assert r.status_code == 201, r.text
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": PW}).json()["access_token"]
    return email, tok


def _count(model, **flt):
    with SessionLocal() as db:
        return db.query(model).filter_by(**flt).count()


def test_candidate_can_edit_profile_and_clear_optional_fields():
    _, tok = _signup("CANDIDATE", "Asha Rao", headline="Old", github_url="https://github.com/a")
    r = client.patch("/api/v1/account/profile", headers=_h(tok), json={"full_name": "Asha R. Rao", "headline": "New headline", "total_years_experience": 3, "github_url": ""})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["full_name"] == "Asha R. Rao" and body["headline"] == "New headline" and body["github_url"] is None
    assert client.get("/api/v1/candidates/me", headers=_h(tok)).json()["headline"] == "New headline"


def test_recruiter_can_edit_company_but_not_candidate_fields():
    _, tok = _signup("RECRUITER", "Ravi K", company_name="Acme")
    ok = client.patch("/api/v1/account/profile", headers=_h(tok), json={"company_name": "Acme Labs", "industry": "AI"})
    assert ok.status_code == 200 and ok.json()["company_name"] == "Acme Labs"
    bad = client.patch("/api/v1/account/profile", headers=_h(tok), json={"headline": "nope"})
    assert bad.status_code == 400


@pytest.mark.parametrize("payload", [{"full_name": ""}, {"phone": "abc"}, {"github_url": "javascript:x"}, {"role": "ADMIN"}, {"email": "a@b.co"}, {"is_active": False}])
def test_invalid_or_forbidden_changes_rejected(payload):
    _, tok = _signup("CANDIDATE", "Valid Name")
    assert client.patch("/api/v1/account/profile", headers=_h(tok), json=payload).status_code in (400, 422)


def test_profile_requires_auth():
    assert client.get("/api/v1/account/profile").status_code == 401


def test_export_contains_own_data_only_and_no_secrets():
    email, tok = _signup("CANDIDATE", "Export Me")
    _, other = _signup("CANDIDATE", "Someone Else")
    data = client.get("/api/v1/account/export", headers=_h(tok)).json()
    text = str(data)
    assert data["account"]["email"] == email and data["account"]["full_name"] == "Export Me"
    assert "password" not in text.lower() and "Someone Else" not in text


def test_delete_requires_password_and_confirmation():
    _, tok = _signup("CANDIDATE", "Keep Me")
    assert client.post("/api/v1/account/delete", headers=_h(tok), json={"password": "Wrong1234", "confirm": "DELETE"}).status_code == 401
    assert client.post("/api/v1/account/delete", headers=_h(tok), json={"password": PW, "confirm": "yes"}).status_code == 400
    assert client.get("/api/v1/auth/me", headers=_h(tok)).status_code == 200


def test_candidate_deletion_removes_everything_and_blocks_login():
    email, ctok = _signup("CANDIDATE", "Gone Soon")
    _, rtok = _signup("RECRUITER", "Rec One", company_name="Acme")
    job = client.post("/api/v1/recruiter/jobs", headers=_h(rtok), json={"title": "Java Dev", "description": "Required Skills:\nJava, Spring Boot\n\nExperience: 2+ years required for this role."}).json()
    assert client.post(f"/api/v1/jobs/{job['job_id']}/apply", headers=_h(ctok)).status_code == 201
    cid = client.get("/api/v1/candidates/me", headers=_h(ctok)).json()["id"]
    assert client.post("/api/v1/chat/threads", headers=_h(rtok), json={"candidate_id": cid, "message": "Hello!"}).status_code in (200, 201)
    assert _count(Application, candidate_id=uuid.UUID(cid)) == 1 and _count(ChatThread) >= 1

    r = client.post("/api/v1/account/delete", headers=_h(ctok), json={"password": PW, "confirm": "DELETE"})
    assert r.status_code == 204, r.text
    assert _count(Application, candidate_id=uuid.UUID(cid)) == 0
    assert _count(ChatThread, candidate_id=uuid.UUID(cid)) == 0
    assert client.post("/api/v1/auth/login", json={"email": email, "password": PW}).status_code == 401
    assert client.get("/api/v1/auth/me", headers=_h(ctok)).status_code == 401
    # recruiter and their job are untouched
    assert client.get("/api/v1/auth/me", headers=_h(rtok)).status_code == 200
    assert _count(Job, id=uuid.UUID(job["job_id"])) == 1


def test_recruiter_deletion_removes_their_jobs_but_not_candidates():
    _, ctok = _signup("CANDIDATE", "Applicant")
    remail, rtok = _signup("RECRUITER", "Leaving Rec", company_name="Gone Inc")
    job = client.post("/api/v1/recruiter/jobs", headers=_h(rtok), json={"title": "Go Dev", "description": "Required Skills:\nGo, Docker\n\nExperience: 1+ years required for this role."}).json()
    client.post(f"/api/v1/jobs/{job['job_id']}/apply", headers=_h(ctok))
    assert client.post("/api/v1/account/delete", headers=_h(rtok), json={"password": PW, "confirm": "DELETE"}).status_code == 204
    assert _count(Job, id=uuid.UUID(job["job_id"])) == 0
    assert _count(Application, job_id=uuid.UUID(job["job_id"])) == 0
    assert client.get("/api/v1/auth/me", headers=_h(ctok)).status_code == 200
    with SessionLocal() as db:
        assert db.query(User).filter(User.email == remail).count() == 0


def test_admin_cannot_self_delete():
    from app.auth.security import hash_password
    with SessionLocal() as db:
        db.add(User(email="adm-x@example.com", password_hash=hash_password(PW), role="ADMIN", full_name="Admin X"))
        db.commit()
    tok = client.post("/api/v1/auth/login", json={"email": "adm-x@example.com", "password": PW}).json()["access_token"]
    assert client.post("/api/v1/account/delete", headers=_h(tok), json={"password": PW, "confirm": "DELETE"}).status_code == 403
