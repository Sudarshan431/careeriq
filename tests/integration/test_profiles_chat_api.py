"""
Integration tests for: richer signup data, explicit job title, candidate names in
ranking, and candidate<->recruiter chat. Runs against any DATABASE_URL (SQLite works):
    RATE_LIMIT_ENABLED=false DATABASE_URL=sqlite:///./test.db pytest tests/integration/test_profiles_chat_api.py
"""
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

from app.main import app  # noqa: E402
from app.db.session import Base, engine  # noqa: E402

client = TestClient(app)


@pytest.fixture(autouse=True, scope="module")
def _schema():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def _email(p):
    return f"{p}-{uuid.uuid4().hex[:8]}@example.com"


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def _register(role, name, **extra):
    email = _email(role.lower())
    body = {"email": email, "password": "StrongPass1", "role": role, "full_name": name, **extra}
    r = client.post("/api/v1/auth/register", json=body)
    assert r.status_code == 201, r.text
    tok = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPass1"}).json()["access_token"]
    return tok


def _candidate(name="Asha Rao"):
    tok = _register("CANDIDATE", name, location="Pune", headline="Backend dev", desired_role="Java Developer",
                    total_years_experience=2, github_url="https://github.com/asha")
    cid = client.get("/api/v1/candidates/me", headers=_h(tok)).json()["id"]
    return tok, cid


def _recruiter(name="Ravi Kumar", company="Acme Corp"):
    return _register("RECRUITER", name, company_name=company, designation="Talent Lead", industry="Software")


def _job(rec_tok, title="Java Backend Engineer"):
    r = client.post("/api/v1/recruiter/jobs", headers=_h(rec_tok), json={
        "title": title, "description": "Required Skills:\nJava, Spring Boot, PostgreSQL\n\nExperience: 2+ years required for this role."})
    assert r.status_code == 201, r.text
    return r.json()


def _apply(ctok, job_id):
    r = client.post(f"/api/v1/jobs/{job_id}/apply", headers=_h(ctok))
    assert r.status_code == 201, r.text


def _recruiter_with_applicant(cname="Asha Rao"):
    """A recruiter, their job, and a candidate who applied to it."""
    rec = _recruiter()
    ctok, cid = _candidate(cname)
    job = _job(rec)
    _apply(ctok, job["job_id"])
    return rec, ctok, cid, job


# ---- 3. richer signup ------------------------------------------------------
def test_candidate_profile_stores_extra_fields():
    tok, _ = _candidate()
    me = client.get("/api/v1/candidates/me", headers=_h(tok)).json()
    assert me["full_name"] == "Asha Rao"
    assert me["headline"] == "Backend dev" and me["desired_role"] == "Java Developer"
    assert me["location"] == "Pune" and me["github_url"] == "https://github.com/asha"


def test_full_name_required():
    r = client.post("/api/v1/auth/register", json={"email": _email("x"), "password": "StrongPass1"})
    assert r.status_code == 422


def test_recruiter_requires_company_name():
    r = client.post("/api/v1/auth/register", json={"email": _email("r"), "password": "StrongPass1", "role": "RECRUITER", "full_name": "No Co"})
    assert r.status_code == 422


@pytest.mark.parametrize("bad", [{"phone": "abc"}, {"linkedin_url": "javascript:alert(1)"}, {"total_years_experience": 99}])
def test_bad_optional_fields_rejected(bad):
    r = client.post("/api/v1/auth/register", json={"email": _email("b"), "password": "StrongPass1", "full_name": "Bad Input", **bad})
    assert r.status_code == 422


def test_me_returns_full_name():
    tok = _recruiter("Priya S")
    assert client.get("/api/v1/auth/me", headers=_h(tok)).json()["full_name"] == "Priya S"


# ---- 2. job title ----------------------------------------------------------
def test_job_requires_title():
    tok = _recruiter()
    r = client.post("/api/v1/recruiter/jobs", headers=_h(tok), json={"description": "Required Skills: Java, Spring Boot for a backend role."})
    assert r.status_code == 422


def test_job_uses_recruiter_title_and_default_company():
    tok = _recruiter(company="Globex")
    job = _job(tok, title="Platform Engineer II")
    assert job["title"] == "Platform Engineer II" and job["company"] == "Globex"
    listed = client.get("/api/v1/jobs", headers=_h(tok)).json()["jobs"]
    mine = [j for j in listed if j["id"] == job["job_id"]][0]
    assert mine["title"] == "Platform Engineer II" and mine["company"] == "Globex"


# ---- 4. names in ranking ---------------------------------------------------
def test_ranked_candidates_include_names_resolved_server_side():
    rec, _, cid, job = _recruiter_with_applicant("Neha Verma")
    listing = client.get("/api/v1/recruiter/candidates", headers=_h(rec)).json()["candidates"]
    assert any(c["candidate_id"] == cid and c["name"] == "Neha Verma" for c in listing)
    # a client-supplied (spoofed) name must NOT be trusted
    r = client.post(f"/api/v1/recruiter/jobs/{job['job_id']}/rank-candidates", headers=_h(rec),
                    json=[{"candidate_id": cid, "name": "Totally Fake", "skills": ["Java"]}])
    assert r.status_code == 200, r.text
    assert r.json()["ranked_candidates"][0]["candidate_name"] == "Neha Verma"


# ---- scoping: recruiters only see their own jobs and applied candidates ----
def test_recruiter_job_list_contains_only_own_jobs():
    rec_a, rec_b = _recruiter("Rec A"), _recruiter("Rec B")
    job_a, job_b = _job(rec_a, "Job of A"), _job(rec_b, "Job of B")
    ids_a = [j["id"] for j in client.get("/api/v1/jobs", headers=_h(rec_a)).json()["jobs"]]
    assert job_a["job_id"] in ids_a and job_b["job_id"] not in ids_a
    ctok, _ = _candidate()
    all_ids = [j["id"] for j in client.get("/api/v1/jobs", headers=_h(ctok)).json()["jobs"]]
    assert job_a["job_id"] in all_ids and job_b["job_id"] in all_ids  # candidates can still browse everything


def test_recruiter_cannot_open_other_recruiters_job():
    rec_a, rec_b = _recruiter("Rec A"), _recruiter("Rec B")
    job_b = _job(rec_b)
    assert client.get(f"/api/v1/jobs/{job_b['job_id']}", headers=_h(rec_a)).status_code == 404
    assert client.get(f"/api/v1/jobs/{job_b['job_id']}/applications", headers=_h(rec_a)).status_code == 403
    assert client.get(f"/api/v1/recruiter/jobs/{job_b['job_id']}/ranked-applicants", headers=_h(rec_a)).status_code == 403


def test_ranked_applicants_contains_only_people_who_applied():
    rec, ctok, applied_id, job = _recruiter_with_applicant("Applied Person")
    _candidate("Never Applied")  # exists, but must not show up anywhere
    r = client.get(f"/api/v1/recruiter/jobs/{job['job_id']}/ranked-applicants", headers=_h(rec))
    assert r.status_code == 200, r.text
    ranked = r.json()["ranked_candidates"]
    assert [c["candidate_name"] for c in ranked] == ["Applied Person"]
    assert ranked[0]["candidate_id"] == applied_id and ranked[0]["status"] == "APPLIED"
    # candidate listing is limited the same way
    names = [c["name"] for c in client.get("/api/v1/recruiter/candidates", headers=_h(rec)).json()["candidates"]]
    assert names == ["Applied Person"]


def test_ranked_applicants_empty_when_nobody_applied():
    rec = _recruiter()
    job = _job(rec)
    _candidate("Bystander")
    assert client.get(f"/api/v1/recruiter/jobs/{job['job_id']}/ranked-applicants", headers=_h(rec)).json() == {"ranked_candidates": []}


def test_other_recruiter_cannot_rank_my_job_or_inject_candidates():
    rec_a, ctok, cid, job = _recruiter_with_applicant()
    rec_b = _recruiter("Intruder")
    assert client.get(f"/api/v1/recruiter/jobs/{job['job_id']}/ranked-applicants", headers=_h(rec_b)).status_code in (403, 404)
    assert client.post(f"/api/v1/recruiter/jobs/{job['job_id']}/rank-candidates", headers=_h(rec_b), json=[{"candidate_id": cid, "skills": ["Java"]}]).status_code == 404
    # owner posting a non-applicant into the legacy endpoint: silently dropped
    _, stranger = _candidate("Stranger")
    r = client.post(f"/api/v1/recruiter/jobs/{job['job_id']}/rank-candidates", headers=_h(rec_a),
                    json=[{"candidate_id": stranger, "skills": ["Java"]}, {"candidate_id": cid, "skills": ["Java"]}])
    assert [c["candidate_id"] for c in r.json()["ranked_candidates"]] == [cid]


# ---- 1. chat ---------------------------------------------------------------
def test_recruiter_starts_chat_candidate_replies_and_read_receipts():
    rec = _recruiter("Ravi Kumar", "Acme Corp")
    ctok, cid = _candidate("Asha Rao")
    _apply(ctok, _job(rec)["job_id"])
    r = client.post("/api/v1/chat/threads", headers=_h(rec), json={"candidate_id": cid, "message": "Hi Asha, interested in a role?"})
    assert r.status_code == 201, r.text
    tid = r.json()["id"]
    assert r.json()["other_party_name"] == "Asha Rao"

    cthreads = client.get("/api/v1/chat/threads", headers=_h(ctok)).json()["threads"]
    t = [x for x in cthreads if x["id"] == tid][0]
    assert t["other_party_name"] == "Ravi Kumar" and t["other_party_detail"] == "Acme Corp" and t["unread_count"] == 1

    msgs = client.get(f"/api/v1/chat/threads/{tid}/messages", headers=_h(ctok)).json()
    assert [m["body"] for m in msgs["messages"]] == ["Hi Asha, interested in a role?"]
    assert msgs["messages"][0]["sent_by_me"] is False
    assert client.get("/api/v1/chat/threads", headers=_h(ctok)).json()["threads"][0]["unread_count"] == 0

    assert client.post(f"/api/v1/chat/threads/{tid}/messages", headers=_h(ctok), json={"body": "Yes please!"}).status_code == 201
    rmsgs = client.get(f"/api/v1/chat/threads/{tid}/messages", headers=_h(rec)).json()["messages"]
    assert [m["body"] for m in rmsgs] == ["Hi Asha, interested in a role?", "Yes please!"]
    assert rmsgs[0]["sent_by_me"] is True and rmsgs[1]["sent_by_me"] is False


def test_starting_again_reuses_same_thread():
    rec, _, cid, _ = _recruiter_with_applicant()
    a = client.post("/api/v1/chat/threads", headers=_h(rec), json={"candidate_id": cid, "message": "one"}).json()["id"]
    b = client.post("/api/v1/chat/threads", headers=_h(rec), json={"candidate_id": cid, "message": "two"}).json()["id"]
    assert a == b
    assert len(client.get(f"/api/v1/chat/threads/{a}/messages", headers=_h(rec)).json()["messages"]) == 2


def test_candidate_can_message_only_recruiter_of_applied_job():
    rec = _recruiter("Ravi Kumar")
    ctok, cid = _candidate()
    job = _job(rec)
    r = client.post("/api/v1/chat/threads", headers=_h(ctok), json={"job_id": job["job_id"], "message": "hello"})
    assert r.status_code == 403  # has not applied yet
    assert client.post(f"/api/v1/jobs/{job['job_id']}/apply", headers=_h(ctok)).status_code in (200, 201)
    r = client.post("/api/v1/chat/threads", headers=_h(ctok), json={"job_id": job["job_id"], "message": "hello"})
    assert r.status_code == 201, r.text
    assert r.json()["other_party_name"] == "Ravi Kumar" and r.json()["job_title"] == "Java Backend Engineer"


def test_third_parties_cannot_read_or_post():
    rec, ctok, cid, _ = _recruiter_with_applicant()
    other_rec = _recruiter("Other Rec")
    other_c, _ = _candidate("Someone Else")
    tid = client.post("/api/v1/chat/threads", headers=_h(rec), json={"candidate_id": cid, "message": "private"}).json()["id"]
    for tok in (other_rec, other_c):
        assert client.get(f"/api/v1/chat/threads/{tid}/messages", headers=_h(tok)).status_code == 404
        assert client.post(f"/api/v1/chat/threads/{tid}/messages", headers=_h(tok), json={"body": "intrude"}).status_code == 404
        assert all(t["id"] != tid for t in client.get("/api/v1/chat/threads", headers=_h(tok)).json()["threads"])


def test_recruiter_cannot_message_candidate_who_did_not_apply():
    rec = _recruiter()
    _, cid = _candidate()
    assert client.post("/api/v1/chat/threads", headers=_h(rec), json={"candidate_id": cid, "message": "hi"}).status_code == 403


def test_message_validation_and_auth():
    rec, _, cid, _ = _recruiter_with_applicant()
    assert client.post("/api/v1/chat/threads", headers=_h(rec), json={"candidate_id": cid, "message": "   "}).status_code == 422
    assert client.post("/api/v1/chat/threads", headers=_h(rec), json={"candidate_id": cid, "message": "x" * 2001}).status_code == 422
    assert client.post("/api/v1/chat/threads", headers=_h(rec), json={"message": "no target"}).status_code == 422
    assert client.get("/api/v1/chat/threads").status_code == 401
    assert client.post("/api/v1/chat/threads", headers=_h(rec), json={"candidate_id": str(uuid.uuid4()), "message": "hi"}).status_code == 404


def test_applicants_list_shows_candidate_name():
    rec, _, _, job = _recruiter_with_applicant("Kiran Patel")
    apps = client.get(f"/api/v1/jobs/{job['job_id']}/applications", headers=_h(rec)).json()
    apps = apps["applications"] if isinstance(apps, dict) else apps
    assert apps[0]["candidate_name"] == "Kiran Patel"


# ---- websocket nudges ------------------------------------------------------
def test_ws_rejects_bad_auth_and_nudges_other_party():
    from starlette.websockets import WebSocketDisconnect

    rec, ctok, cid, job = _recruiter_with_applicant()
    # bad token -> closed with 4401
    with client.websocket_connect("/api/v1/chat/ws") as ws:
        ws.send_json({"type": "auth", "token": "garbage"})
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
        assert exc.value.code == 4401
    # non-auth first frame -> closed
    with client.websocket_connect("/api/v1/chat/ws") as ws:
        ws.send_json({"hello": "world"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    # candidate connects; recruiter messages; candidate gets a content-free nudge
    start = client.post("/api/v1/chat/threads", headers=_h(rec), json={"candidate_id": cid, "message": "Hi there"})
    thread_id = start.json()["id"]
    with client.websocket_connect("/api/v1/chat/ws") as ws:
        ws.send_json({"type": "auth", "token": ctok})
        assert ws.receive_json() == {"type": "ready"}
        ws.send_text("ping")
        assert ws.receive_json() == {"type": "pong"}
        r = client.post(f"/api/v1/chat/threads/{thread_id}/messages", headers=_h(rec), json={"body": "secret text"})
        assert r.status_code == 201
        evt = ws.receive_json()
        assert evt == {"type": "message", "thread_id": thread_id}  # no message body over the socket
