from sqlalchemy import text

from app.extensions import db
from app.models import AuditLog, Employee

from .conftest import PASSWORD, login


def test_database_connection(ctx):
    assert db.session.execute(text("SELECT 1")).scalar() == 1


def test_health_endpoint(client, world):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.get_json()["database"] == "up"


def test_login_success(client, world):
    r = client.post("/api/auth/login", json={"email": "agent1@t.example", "password": PASSWORD})
    body = r.get_json()
    assert r.status_code == 200
    assert body["token"] and body["user"]["role"] == "agent"
    assert "password_hash" not in body["user"] and "password" not in body["user"]


def test_login_email_case_insensitive(client, world):
    r = client.post("/api/auth/login", json={"email": "AGENT1@T.EXAMPLE", "password": PASSWORD})
    assert r.status_code == 200


def test_invalid_password_and_unknown_email_give_same_generic_error(client, world):
    a = client.post("/api/auth/login", json={"email": "agent1@t.example", "password": "wrong"})
    b = client.post("/api/auth/login", json={"email": "nobody@t.example", "password": "wrong"})
    assert a.status_code == b.status_code == 401
    assert a.get_json()["error"]["message"] == b.get_json()["error"]["message"] == "Invalid email or password"


def test_inactive_user_cannot_login(client, world):
    r = client.post("/api/auth/login", json={"email": "gone@t.example", "password": PASSWORD})
    assert r.status_code == 401


def test_login_validation(client, world):
    assert client.post("/api/auth/login", json={"email": "not-an-email", "password": "x"}).status_code == 422
    assert client.post("/api/auth/login", json={}).status_code == 422


def test_failed_login_is_audited(client, world):
    client.post("/api/auth/login", json={"email": "agent1@t.example", "password": "bad"})
    db.session.expire_all()
    assert db.session.query(AuditLog).filter_by(action="auth.login_failed").count() == 1


def test_password_is_hashed(world):
    e = db.session.query(Employee).filter_by(email="agent1@t.example").one()
    assert e.password_hash != PASSWORD and PASSWORD not in e.password_hash
    assert e.check_password(PASSWORD) and not e.check_password("other")


def test_me_requires_auth(client, world):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/requests").status_code == 401


def test_me_returns_current_user(client, a1_h):
    r = client.get("/api/auth/me", headers=a1_h)
    assert r.status_code == 200 and r.get_json()["user"]["email"] == "agent1@t.example"


def test_tampered_token_rejected(client, a1_h):
    bad = {"Authorization": a1_h["Authorization"][:-3] + "abc"}
    assert client.get("/api/auth/me", headers=bad).status_code == 401


def test_logout_revokes_token(client, a1_h):
    assert client.post("/api/auth/logout", headers=a1_h).status_code == 200
    assert client.get("/api/auth/me", headers=a1_h).status_code == 401


def test_deactivated_user_token_stops_working(client, world, a1_h):
    db.session.query(Employee).filter_by(id=world.emp_ids["agent1"]).update({"is_active": False})
    db.session.commit()
    assert client.get("/api/auth/me", headers=a1_h).status_code == 401


def test_errors_do_not_leak_internals(client, world):
    r = client.get("/api/nope")
    assert r.status_code == 404 and "Traceback" not in r.get_data(as_text=True)
    assert set(r.get_json()["error"]) >= {"code", "message"}


def test_login_helper_roles(client, world):
    for email in ("admin@t.example", "manager@t.example"):
        assert login(client, email)["Authorization"].startswith("Bearer ")
