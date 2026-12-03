"""Deterministic synthetic dataset for the performance tests and benchmark.

Bulk-loads N tickets (default 10,000) with customers, employees, AI analyses and history into a
dedicated database whose name must end in ``_perf``. All data is fictional. Keyword frequencies are
controlled so search selectivity is realistic and tests can verify results against ground truth.
"""
import json
import random
from datetime import timedelta

from sqlalchemy import insert, text

from app.extensions import db
from app.models import AIAnalysis, Customer, Department, Employee, RequestHistory, SLARule, SupportRequest
from app.models.base import utcnow
from app.services.sla_service import DEFAULT_SLA_HOURS, DEFAULT_WARN_HOURS

CATEGORIES = ["Technical Issue", "Payment and Billing", "Account Access", "Security", "Service Outage",
              "Delivery", "General Complaint", "Other"]
CAT_W = [22, 26, 16, 6, 4, 14, 8, 4]
PRIORITIES = ["Critical", "High", "Medium", "Low"]
PRI_W = [4, 16, 45, 35]
STATUSES = ["New", "Assigned", "In Progress", "Waiting for Customer", "Resolved", "Closed"]
STA_W = [6, 6, 8, 4, 30, 46]  # mostly closed, as in a real long-lived system
OPEN = {"New", "Assigned", "In Progress", "Waiting for Customer"}

FILLER = ("the customer reports that this has been happening since last week and they would like an update on "
          "progress please advise regarding next steps thank you for looking into it again order account service "
          "website page email phone app dashboard report upload download screen error message timeout slow").split()
# keyword -> approximate share of tickets containing it (used for selectivity + ground-truth checks)
KEYWORDS = {"refund": 0.03, "invoice": 0.06, "password": 0.05, "outage": 0.01, "chargeback": 0.002}
FIRST = ["Aarav", "Maya", "Liam", "Sofia", "Noah", "Zara", "Ethan", "Priya", "Lucas", "Amara", "Oliver", "Mei",
         "Diego", "Fatima", "Henry", "Isla", "Kenji", "Layla", "Marco", "Nina", "Omar", "Paula", "Quinn", "Rosa"]
LAST = ["Sharma", "Patel", "Nguyen", "Garcia", "Kim", "Okafor", "Rossi", "Silva", "Novak", "Haddad", "Larsen",
        "Mensah", "Tanaka", "Walker", "Costa", "Dubois", "Evans", "Fischer", "Gupta", "Ibrahim"]


def assert_perf_db():
    name = db.engine.url.database or ""
    if not name.endswith("_perf"):
        raise RuntimeError(f"refusing to touch database '{name}': performance data may only be loaded into *_perf")


def _chunks(rows, n=2000):
    for i in range(0, len(rows), n):
        yield rows[i:i + n]


def _bulk(model, rows):
    for chunk in _chunks(rows):
        db.session.execute(insert(model), chunk)


def reset_schema():
    assert_perf_db()
    db.drop_all()
    db.create_all()


def load(tickets: int = 10_000, seed: int = 42) -> dict:
    """Populate the (empty) perf database. Returns facts the tests need."""
    assert_perf_db()
    rng = random.Random(seed)
    now = utcnow()

    for p in PRIORITIES:
        db.session.add(SLARule(priority=p, resolve_hours=DEFAULT_SLA_HOURS[p], warn_hours=DEFAULT_WARN_HOURS[p]))
    depts = [Department(name=f"Dept {i}") for i in range(5)]
    db.session.add_all(depts)
    db.session.flush()
    pw = Employee(name="x", email="x@x.x", role="agent")
    pw.set_password("Perf@12345")  # hash once, reuse for every synthetic employee
    employees = [Employee(name=f"Perf Employee {i}", email=f"emp{i}@perf.example", password_hash=pw.password_hash,
                          role="admin" if i == 0 else "manager" if i < 3 else "agent",
                          department_id=depts[i % 5].id) for i in range(25)]
    db.session.add_all(employees)
    db.session.flush()
    emp_ids = [e.id for e in employees]
    agent_ids = [e.id for e in employees if e.role == "agent"]

    n_customers = max(200, tickets // 5)
    cust_rows = [{"id": i + 1, "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}", "email": f"cust{i + 1}@example.com",
                  "phone": f"+1-555-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}",
                  "created_at": now - timedelta(days=rng.randint(200, 900))} for i in range(n_customers)]
    _bulk(Customer, cust_rows)

    # a few "heavy" customers with many tickets (repeat complainers) + long tail
    heavy = [rng.randint(1, n_customers) for _ in range(20)]
    req_rows, ai_rows, hist_rows = [], [], []
    hid = 0
    kw_items = list(KEYWORDS.items())
    for i in range(1, tickets + 1):
        cat = rng.choices(CATEGORIES, CAT_W)[0]
        pri = rng.choices(PRIORITIES, PRI_W)[0]
        status = rng.choices(STATUSES, STA_W)[0]
        cust = rng.choice(heavy) if rng.random() < 0.08 else rng.randint(1, n_customers)
        created = now - timedelta(minutes=rng.randint(10, 180 * 24 * 60))
        due = created + timedelta(hours=DEFAULT_SLA_HOURS[pri])
        is_open = status in OPEN
        if is_open and rng.random() < 0.8:  # most open tickets are still inside their SLA window
            created = now - timedelta(hours=rng.uniform(0.2, 0.9) * DEFAULT_SLA_HOURS[pri])
            due = created + timedelta(hours=DEFAULT_SLA_HOURS[pri])
        assignee = None if status == "New" else rng.choice(agent_ids if rng.random() < 0.9 else emp_ids)
        words = rng.choices(FILLER, k=rng.randint(15, 45))
        marks = [k for k, share in kw_items if rng.random() < share]
        for m in marks:
            words.insert(rng.randint(0, len(words)), m)
        desc = " ".join(words).capitalize() + "."
        subject = f"{cat} issue #{i}" + (f" about {marks[0]}" if marks else "")
        updated = min(now, created + timedelta(minutes=rng.randint(5, 3000)))
        req_rows.append(dict(id=i, customer_id=cust, subject=subject, description=desc, category=cat, priority=pri,
                             status=status, assigned_employee_id=assignee, escalated=(pri == "Critical" and rng.random() < 0.2),
                             created_at=created, updated_at=updated, due_at=due,
                             resolved_at=None if is_open else updated))
        ai_rows.append(dict(request_id=i, model_name="perf-seed", model_version="1", source="rules_only",
                            recommended_category=cat, recommended_priority=pri, severity="Medium",
                            business_impact="Medium", time_sensitivity="Medium", reasoning="synthetic",
                            suggested_action="synthetic", rules_triggered=json.dumps([]), created_at=created))
        hid += 1
        hist_rows.append(dict(id=hid, request_id=i, updated_by=None, event_type="created", new_status="New",
                              new_priority=pri, comment="Ticket created", created_at=created))
        if assignee:
            hid += 1
            hist_rows.append(dict(id=hid, request_id=i, updated_by=assignee, event_type="assignment", new_assignee_id=assignee,
                                  previous_status="New", new_status="Assigned", created_at=created + timedelta(minutes=5)))
        if status not in ("New", "Assigned"):
            hid += 1
            hist_rows.append(dict(id=hid, request_id=i, updated_by=assignee, event_type="status_change",
                                  previous_status="Assigned", new_status=status, created_at=updated))
    for rows in (req_rows,):
        _bulk(SupportRequest, rows)
    _bulk(AIAnalysis, ai_rows)
    # insertmanyvalues needs uniform keys per statement: normalise history rows
    keys = {k for r in hist_rows for k in r}
    for r in hist_rows:
        for k in keys:
            r.setdefault(k, None)
    _bulk(RequestHistory, hist_rows)
    db.session.commit()
    db.session.execute(text("ANALYZE TABLE support_requests, customers, request_history, ai_analysis, employees"))
    return {"tickets": tickets, "customers": n_customers, "employees": len(employees),
            "history_rows": len(hist_rows), "heavy_customers": heavy, "agent_ids": agent_ids,
            "admin_id": employees[0].id, "manager_id": employees[1].id}
