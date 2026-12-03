from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, text

from app import create_app
from app.ai.fake import FakeProvider
from app.config import TestConfig, _db_uri
from app.extensions import db
from app.models import Customer, Department, Employee, RequestHistory, SupportRequest
from app.models.base import utcnow
from app.services import sla_service

PASSWORD = "Passw0rd!test"
TABLES = ["request_history", "ai_analysis", "support_requests", "audit_logs", "token_denylist",
          "customers", "employees", "departments", "sla_rules"]


@pytest.fixture(scope="session")
def app():
    name = TestConfig.SQLALCHEMY_DATABASE_URI.split("?")[0].rsplit("/", 1)[1]
    assert name.endswith("_test"), f"refusing to run tests against non-test database '{name}'"
    eng = create_engine(_db_uri(""))
    with eng.connect() as c:
        c.execute(text(f"CREATE DATABASE IF NOT EXISTS `{name}` CHARACTER SET utf8mb4"))
        c.commit()
    eng.dispose()
    application = create_app(TestConfig)
    with application.app_context():
        db.drop_all()
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture(autouse=True)
def _clean(app):
    FakeProvider.instance().__init__()  # reset flags (fail, overrides, scripted calls)
    yield
    with app.app_context():
        db.session.remove()
        db.session.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for t in TABLES:
            db.session.execute(text(f"TRUNCATE TABLE {t}"))
        db.session.execute(text("SET FOREIGN_KEY_CHECKS=1"))
        db.session.commit()
        db.session.remove()


@pytest.fixture
def ctx(app):
    with app.app_context():
        yield


@pytest.fixture
def client(app):
    return app.test_client()


def make_ticket(customer, subject="Test ticket", priority="Medium", status="New", category="Technical Issue",
                assignee=None, hours_ago=1, desc="A sufficiently long description of the problem."):
    created = utcnow() - timedelta(hours=hours_ago)
    t = SupportRequest(customer_id=customer.id, subject=subject, description=desc, category=category,
                       priority=priority, status=status, assigned_employee_id=assignee.id if assignee else None,
                       created_at=created, updated_at=created, due_at=sla_service.compute_due_at(created, priority),
                       resolved_at=created + timedelta(hours=1) if status in ("Resolved", "Closed") else None)
    db.session.add(t)
    db.session.flush()
    db.session.add(RequestHistory(request_id=t.id, event_type="created", new_status=status, new_priority=priority,
                                  created_at=created, comment="Ticket created"))
    return t


@pytest.fixture
def world(ctx):
    sla_service.seed_default_rules()
    dept = Department(name="Support")
    db.session.add(dept)
    db.session.flush()

    def emp(name, email, role, active=True):
        e = Employee(name=name, email=email, role=role, department_id=dept.id, is_active=active)
        e.set_password(PASSWORD)
        db.session.add(e)
        return e

    admin, manager = emp("Admin A", "admin@t.example", "admin"), emp("Manager M", "manager@t.example", "manager")
    agent1, agent2 = emp("Agent One", "agent1@t.example", "agent"), emp("Agent Two", "agent2@t.example", "agent")
    inactive = emp("Gone G", "gone@t.example", "agent", active=False)
    c1 = Customer(name="Cust One", email="c1@example.com", phone="+1-555-0001")
    c2 = Customer(name="Cust Two", email="c2@example.com", phone="+1-555-0002")
    db.session.add_all([c1, c2])
    db.session.flush()
    w = SimpleNamespace(admin=admin, manager=manager, agent1=agent1, agent2=agent2, inactive=inactive,
                        c1=c1, c2=c2, dept=dept)
    w.t_crit = make_ticket(c1, "Account hacked", "Critical", "In Progress", "Security", agent1, hours_ago=2)
    w.t_high_overdue = make_ticket(c1, "Charged twice", "High", "Assigned", "Payment and Billing", agent1, hours_ago=30)
    w.t_med_unassigned = make_ticket(c2, "Slow dashboard", "Medium", "New", "Technical Issue", None, hours_ago=3)
    w.t_other_agent = make_ticket(c2, "Delivery late", "Medium", "In Progress", "Delivery", agent2, hours_ago=5)
    w.t_low_resolved = make_ticket(c1, "Dark mode idea", "Low", "Resolved", "Other", agent1, hours_ago=50)
    w.t_closed = make_ticket(c2, "Old billing", "Medium", "Closed", "Payment and Billing", agent2, hours_ago=90)
    db.session.commit()
    w.ids = {k: v.id for k, v in vars(w).items() if k.startswith("t_")}
    w.emp_ids = {"admin": admin.id, "manager": manager.id, "agent1": agent1.id, "agent2": agent2.id}
    w.c1_id, w.c2_id = c1.id, c2.id
    return w


def login(client, email):
    r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.get_json()
    return {"Authorization": f"Bearer {r.get_json()['token']}"}


@pytest.fixture
def admin_h(client, world):
    return login(client, "admin@t.example")


@pytest.fixture
def mgr_h(client, world):
    return login(client, "manager@t.example")


@pytest.fixture
def a1_h(client, world):
    return login(client, "agent1@t.example")


@pytest.fixture
def a2_h(client, world):
    return login(client, "agent2@t.example")


@pytest.fixture
def fake_ai():
    return FakeProvider.instance()
