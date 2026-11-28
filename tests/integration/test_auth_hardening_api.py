"""Refresh rotation + reuse detection, lockout, password reset/change, email verification."""
import sys
import uuid
from datetime import datetime, timedelta, timezone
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

from app.core.config import settings  # noqa: E402
from app.db.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import token_service  # noqa: E402

client = TestClient(app)
PW = "StrongPass1"


@pytest.fixture(autouse=True, scope="module")
def _schema():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def _user():
    email = f"u-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": PW, "full_name": "Test User"})
    assert r.status_code == 201, r.text
    return email


def _login(email, pw=PW):
    return client.post("/api/v1/auth/login", json={"email": email, "password": pw})


def test_login_returns_refresh_token_and_refresh_rotates():
    email = _user()
    t = _login(email).json()
    assert t["refresh_token"]
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]})
    assert r.status_code == 200
    t2 = r.json()
    assert t2["refresh_token"] != t["refresh_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {t2['access_token']}"}).status_code == 200


def test_refresh_token_reuse_revokes_family(monkeypatch):
    monkeypatch.setattr(token_service, "REUSE_GRACE_SECONDS", -1)  # treat any reuse as theft
    email = _user()
    t = _login(email).json()
    t2 = client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]}).json()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401  # reuse
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t2["refresh_token"]}).status_code == 401  # family dead


def test_immediate_retry_within_grace_does_not_kill_session():
    email = _user()
    t = _login(email).json()
    t2 = client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]}).json()
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t2["refresh_token"]}).status_code == 200


def test_garbage_and_logout():
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": "nope"}).status_code == 401
    email = _user()
    t = _login(email).json()
    assert client.post("/api/v1/auth/logout", json={"refresh_token": t["refresh_token"]}).status_code == 204
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 401


def test_lockout_after_repeated_failures_then_expires():
    email = _user()
    for _ in range(settings.max_failed_logins):
        assert _login(email, "WrongPass9").status_code == 401
    r = _login(email)  # correct password but locked
    assert r.status_code == 423 and r.json()["error"]["code"] == "ACCOUNT_LOCKED"
    with SessionLocal() as db:
        from app.db.models.user import User
        u = db.query(User).filter(User.email == email).one()
        u.locked_until = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert _login(email).status_code == 200


def test_unknown_email_and_wrong_password_look_identical():
    a = _login("nobody-here@example.com", PW)
    b = _login(_user(), "WrongPass9")
    assert a.status_code == b.status_code == 401
    assert a.json()["error"]["code"] == b.json()["error"]["code"]


def _capture_tokens(monkeypatch):
    sent = []
    import app.services.auth_service as svc
    monkeypatch.setattr(svc, "send_email", lambda to, subject, body: sent.append((to, subject, body)) or True)
    return sent


def _token_from(body):
    return body.split("token=")[1].split()[0]


def test_password_reset_flow(monkeypatch):
    sent = _capture_tokens(monkeypatch)
    email = _user()
    old = _login(email).json()
    r = client.post("/api/v1/auth/password/forgot", json={"email": email})
    assert r.status_code == 202
    # unknown email: same response, nothing sent
    n = len(sent)
    assert client.post("/api/v1/auth/password/forgot", json={"email": "ghost@example.com"}).status_code == 202
    assert len(sent) == n
    token = _token_from(sent[-1][2])
    assert client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "short"}).status_code == 422
    assert client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "BrandNew123"}).status_code == 200
    assert client.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "BrandNew123"}).status_code == 400  # single use
    assert _login(email, PW).status_code == 401
    assert _login(email, "BrandNew123").status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": old["refresh_token"]}).status_code == 401  # sessions revoked


def test_change_password_requires_current_password():
    email = _user()
    t = _login(email).json()
    h = {"Authorization": f"Bearer {t['access_token']}"}
    assert client.post("/api/v1/auth/password/change", headers=h, json={"current_password": "Wrong123x", "new_password": "NewPass123"}).status_code == 401
    assert client.post("/api/v1/auth/password/change", headers=h, json={"current_password": PW, "new_password": "NewPass123"}).status_code == 200
    assert _login(email, "NewPass123").status_code == 200


def test_email_verification_flow_and_enforcement(monkeypatch):
    sent = _capture_tokens(monkeypatch)
    email = _user()
    assert sent and sent[-1][0] == email
    monkeypatch.setattr(settings, "require_email_verification", True)
    r = _login(email)
    assert r.status_code == 403 and r.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"
    token = _token_from(sent[-1][2])
    assert client.post("/api/v1/auth/email/verify", json={"token": token}).status_code == 200
    ok = _login(email)
    assert ok.status_code == 200
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {ok.json()['access_token']}"}).json()
    assert me["email_verified"] is True
    assert client.post("/api/v1/auth/email/verify", json={"token": "bad"}).status_code == 400


def test_purge_expired_tokens_only_removes_old_ones():
    import importlib.util
    spec = importlib.util.spec_from_file_location("purge", Path(__file__).resolve().parents[2] / "scripts/ops/purge_expired.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    from app.db.models.auth_token import RefreshToken
    email = _user()
    t = _login(email).json()  # live token must survive the purge
    with SessionLocal() as db:
        from app.db.models.user import User
        uid = db.query(User).filter(User.email == email).one().id
        db.add(RefreshToken(user_id=uid, family_id=uuid.uuid4(), token_hash="x" * 64, expires_at=datetime.now(timezone.utc) - timedelta(days=30)))
        db.commit()
        out = mod.purge(db, grace_days=7)
        assert out["refresh_tokens"] >= 1
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": t["refresh_token"]}).status_code == 200
