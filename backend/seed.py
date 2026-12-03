"""Seed realistic *synthetic* data. Usage:  python seed.py [--reset]

Requires migrations applied (flask db upgrade). Fully deterministic (fixed RNG seed).
All people/emails are fictional (example domains). Demo password comes from SEED_DEMO_PASSWORD
(default below) and is for local demos only.
"""
import json
import os
import random
import sys
from datetime import timedelta

from sqlalchemy import text

from app import create_app
from app.ai import rules
from app.ai.prioritiser import _rules_only
from app.constants import CLOSED_STATUSES, PRIORITIES
from app.extensions import db
from app.models import (
    AIAnalysis,
    AuditLog,
    Customer,
    Department,
    Employee,
    RequestHistory,
    SupportRequest,
)
from app.models.base import utcnow
from app.services import sla_service

DEMO_PASSWORD = os.getenv("SEED_DEMO_PASSWORD", "Demo@12345")
DOMAIN = "supportdesk.example"

FIRST = ["Aarav", "Maya", "Liam", "Sofia", "Noah", "Zara", "Ethan", "Priya", "Lucas", "Amara", "Oliver", "Mei",
         "Diego", "Fatima", "Henry", "Isla", "Kenji", "Layla", "Marco", "Nina", "Omar", "Paula", "Quinn", "Rosa",
         "Sam", "Tara", "Umar", "Vera", "Wei", "Yara"]
LAST = ["Sharma", "Patel", "Nguyen", "Garcia", "Kim", "Okafor", "Rossi", "Silva", "Novak", "Haddad", "Larsen",
        "Mensah", "Tanaka", "Walker", "Costa", "Dubois", "Evans", "Fischer", "Gupta", "Ibrahim"]

DEPARTMENTS = ["Technical Support", "Billing & Payments", "Security & Fraud", "Customer Care", "Logistics"]
STAFF = [  # name, email-local, role, department
    ("Alex Morgan", "admin", "admin", "Customer Care"),
    ("Priya Raman", "manager1", "manager", "Technical Support"),
    ("Daniel Brooks", "manager2", "manager", "Billing & Payments"),
    ("Chloe Bennett", "agent1", "agent", "Technical Support"),
    ("Marcus Reid", "agent2", "agent", "Billing & Payments"),
    ("Aisha Khan", "agent3", "agent", "Security & Fraud"),
    ("Tomas Berg", "agent4", "agent", "Logistics"),
]

# (category, subject, description, base priority)
T = [
    ("Account Access", "Unable to log in to my account",
     "I can't log in to my account since this morning. It keeps saying my credentials are invalid even though I'm sure they are correct.", "Medium"),
    ("Account Access", "Password reset email never arrives",
     "I requested a password reset three times but the reset email never arrives. I checked spam. Password reset failure is blocking me from my orders.", "Medium"),
    ("Account Access", "Locked out after too many attempts",
     "My account is locked out after a few failed attempts and the unlock link does not work. Please help me regain access.", "Medium"),
    ("Security", "Suspicious login activity on my account",
     "I received a login notification from an unknown location. I did not sign in and I'm worried about suspicious activity on my account.", "Critical"),
    ("Security", "Someone else accessed my account",
     "My account has been accessed by someone else. I can see orders I never placed and I can no longer access my account.", "Critical"),
    ("Security", "Unauthorized transaction on my card",
     "There is an unauthorized transaction of ${amount} on my card linked to your service. I did not make this purchase.", "Critical"),
    ("Payment and Billing", "Payment deducted but order not confirmed",
     "${amount} was deducted from my bank account but my order #{order} was not confirmed and I received no confirmation email.", "High"),
    ("Payment and Billing", "Charged twice for the same subscription",
     "I was charged twice for my monthly subscription this month (${amount} each). Please refund the duplicate charge.", "High"),
    ("Payment and Billing", "Incorrect invoice amount",
     "The invoice for order #{order} shows ${amount} but the agreed price was lower. Please correct the invoice.", "Medium"),
    ("Payment and Billing", "Refund still not received",
     "My refund of ${amount} for order #{order} was approved {n} days ago but has not reached my account.", "Medium"),
    ("Payment and Billing", "Repeated billing issue on my account",
     "This is the third time my billing has been wrong. I keep being charged a fee I never agreed to. Please fix this permanently.", "High"),
    ("Delivery", "Delayed delivery for my order",
     "My order #{order} was supposed to arrive {n} days ago and the delivery is delayed. Tracking has not updated.", "Medium"),
    ("Delivery", "Package marked delivered but missing",
     "Tracking says my package for order #{order} was delivered but I never received it. The package is missing.", "High"),
    ("Delivery", "Wrong item delivered",
     "I received the wrong item in order #{order}. I need the correct item sent as soon as possible.", "Medium"),
    ("Technical Issue", "App crashes when I open invoices",
     "The mobile app crashes every time I open the invoices screen. I'm on the latest version.", "Medium"),
    ("Technical Issue", "Cannot upload documents",
     "Uploading a PDF fails with an error after reaching 100%. I've tried different browsers.", "Medium"),
    ("Technical Issue", "Dashboard loads very slowly",
     "My dashboard takes over a minute to load since last week. It was fast before.", "Low"),
    ("Technical Issue", "Notification emails duplicated",
     "I receive every notification email twice. It's annoying but not blocking anything.", "Low"),
    ("General Complaint", "Poor experience with support agent",
     "The agent I spoke with yesterday was dismissive and did not resolve my problem. I'd like a follow-up.", "Low"),
    ("General Complaint", "Considering legal action over repeated failures",
     "After {n} unanswered tickets I am considering legal action. I expect a response from a manager.", "High"),
    ("Other", "Question about changing my billing address",
     "How do I change the billing address on my account? I couldn't find the option.", "Low"),
    ("Other", "Feature suggestion: dark mode",
     "It would be great to have a dark mode in the web app. Just a suggestion.", "Low"),
]
OUTAGE = ("Service Outage", "Website unavailable for multiple customers",
          "The website is down and not loading. Multiple customers on our team report they cannot place orders at all.", "Critical")
OUTAGE_MILD = ("Service Outage", "Checkout page not working",
               "The checkout page is not responding for me; the site works otherwise.", "High")


def fill(s, rng):
    return (s.replace("{order}", str(rng.randint(100000, 999999))).replace("{amount}", f"{rng.randint(9, 480)}.{rng.randint(0, 99):02d}")
            .replace("{n}", str(rng.randint(2, 9))).replace("${amount}", "$" + f"{rng.randint(9, 480)}.{rng.randint(0, 99):02d}"))


def reset_tables():
    db.session.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    for t in ["request_history", "ai_analysis", "support_requests", "audit_logs", "token_denylist",
              "customers", "employees", "departments", "sla_rules"]:
        db.session.execute(text(f"TRUNCATE TABLE {t}"))
    db.session.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    db.session.commit()


def main():
    reset = "--reset" in sys.argv
    app = create_app()
    with app.app_context():
        if db.session.query(Employee).count() and not reset:
            print("Database already seeded. Use --reset to wipe and reseed.")
            return
        if reset:
            reset_tables()
        rng = random.Random(42)
        now = utcnow()

        sla_service.seed_default_rules()
        depts = {n: Department(name=n) for n in DEPARTMENTS}
        db.session.add_all(depts.values())
        db.session.flush()
        staff = []
        for name, local, role, dept in STAFF:
            e = Employee(name=name, email=f"{local}@{DOMAIN}", role=role, department_id=depts[dept].id)
            e.set_password(DEMO_PASSWORD)
            staff.append(e)
        db.session.add_all(staff)
        db.session.flush()
        agents = [e for e in staff if e.role == "agent"]
        managers = [e for e in staff if e.role == "manager"]
        workers = agents + managers

        customers = []
        for i in range(120):
            f, l = rng.choice(FIRST), rng.choice(LAST)
            customers.append(Customer(name=f"{f} {l}", email=f"{f.lower()}.{l.lower()}{i + 1}@example.com",
                                      phone=f"+1-555-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}",
                                      created_at=now - timedelta(days=rng.randint(60, 400))))
        db.session.add_all(customers)
        db.session.flush()
        if customers[101].id != 102:
            print(f"Warning: demo customer is id {customers[101].id}, not 102 (run with --reset on a fresh DB).")

        plan = []  # (customer_id, template, created_at, forced_status or None)

        def when(max_days_ago, min_hours=1):
            return now - timedelta(hours=rng.uniform(min_hours, max_days_ago * 24))

        # customer 102: guaranteed unresolved history, incl. repeated billing complaints
        cid = customers[101].id
        plan += [(cid, T[6], when(6), "In Progress"), (cid, T[10], when(12), "Assigned"),
                 (cid, T[11], when(3), "New"), (cid, T[1], when(40), "Resolved")]
        # repeat complainers
        for c in rng.sample(customers, 14):
            if c.id == cid:
                continue
            tpl = rng.choice([T[7], T[10], T[1], T[11], T[9]])
            for _ in range(rng.randint(3, 6)):
                plan.append((c.id, tpl, when(45), None))
        # outage cluster in the last 3 hours (different customers)
        for c in rng.sample(customers, 6):
            plan.append((c.id, OUTAGE, now - timedelta(minutes=rng.randint(5, 170)), rng.choice(["New", "New", "In Progress"])))
        # general population
        while len(plan) < 350:
            c = rng.choice(customers)
            tpl = rng.choice(T + [OUTAGE_MILD])
            plan.append((c.id, tpl, when(45), None))

        status_pool = (["New"] * 13 + ["Assigned"] * 12 + ["In Progress"] * 18 + ["Waiting for Customer"] * 8
                       + ["Resolved"] * 30 + ["Closed"] * 19)
        created = 0
        for customer_id, (cat, subj, desc, base_p), created_at, forced in plan:
            status = forced or rng.choice(status_pool)
            text_desc = fill(desc, rng)
            subject = fill(subj, rng)
            is_open = status not in CLOSED_STATUSES
            analysis = _rules_only(f"{subject}\n{text_desc}", rules.evaluate(f"{subject}\n{text_desc}"))
            priority = base_p
            overridden = rng.random() < 0.10 and priority != "Critical"
            if is_open and not forced:
                # ~80% of open tickets are still inside their SLA window, ~20% are overdue (realistic mix)
                sla_h = sla_service.resolve_hours(priority)
                age_h = rng.uniform(0.2, 0.9) * sla_h if rng.random() < 0.8 else sla_h * rng.uniform(1.1, 3) + rng.uniform(0, 24)
                created_at = now - timedelta(hours=age_h)
            if overridden:  # managers only nudge priority by one level, never to Critical
                i = PRIORITIES.index(priority)
                nudged = [PRIORITIES[j] for j in (i - 1, i + 1) if 0 <= j < len(PRIORITIES) and PRIORITIES[j] != "Critical"]
                if nudged:
                    priority = rng.choice(nudged)
                overridden = priority != analysis.recommended_priority
            assignee = None if status == "New" else rng.choice(workers if cat != "Security" else agents[2:3] + managers)
            if status == "New" and rng.random() < 0.15:
                assignee = None
            r = SupportRequest(customer_id=customer_id, subject=subject, description=text_desc, category=cat,
                               priority=priority, status=status, assigned_employee_id=assignee.id if assignee else None,
                               created_at=created_at, updated_at=created_at,
                               due_at=sla_service.compute_due_at(created_at, priority),
                               escalated=(priority == "Critical" and rng.random() < 0.2))
            db.session.add(r)
            db.session.flush()
            db.session.add(AIAnalysis(request_id=r.id, model_name="rules-engine", model_version="seed", source="rules_only",
                                      recommended_category=analysis.category, recommended_priority=analysis.recommended_priority,
                                      severity=analysis.severity, business_impact=analysis.business_impact,
                                      time_sensitivity=analysis.time_sensitivity, reasoning=analysis.reasoning,
                                      suggested_action=analysis.suggested_action,
                                      rules_triggered=json.dumps([h.name for h in rules.evaluate(f"{subject}\n{text_desc}")]),
                                      created_at=created_at))
            t = created_at
            hist = [RequestHistory(request_id=r.id, event_type="created", new_status="New", new_priority=priority,
                                   comment="Ticket created", created_at=t, updated_by=None)]
            if overridden:
                t += timedelta(minutes=rng.randint(5, 60))
                m = rng.choice(managers)
                hist.append(RequestHistory(request_id=r.id, event_type="priority_change", updated_by=m.id,
                                           previous_priority=analysis.recommended_priority, new_priority=priority,
                                           override_reason="Adjusted after reviewing customer history and context.", created_at=t))
            if assignee:
                t += timedelta(minutes=rng.randint(5, 120))
                hist.append(RequestHistory(request_id=r.id, event_type="assignment", updated_by=rng.choice(managers).id,
                                           new_assignee_id=assignee.id, previous_status="New", new_status="Assigned", created_at=t))
                path = ["In Progress", "Waiting for Customer", "Resolved", "Closed"]
                target = path.index(status) if status in path else -1
                prev = "Assigned"
                for s in path[: target + 1] if target >= 0 else []:
                    t += timedelta(minutes=rng.randint(20, 600))
                    hist.append(RequestHistory(request_id=r.id, event_type="status_change", updated_by=assignee.id,
                                               previous_status=prev, new_status=s, created_at=min(t, now)))
                    prev = s
                if rng.random() < 0.6:
                    t += timedelta(minutes=rng.randint(5, 200))
                    hist.append(RequestHistory(request_id=r.id, event_type="comment", updated_by=assignee.id,
                                               comment=rng.choice(["Contacted the customer for more details.",
                                                                   "Checked logs; investigating root cause.",
                                                                   "Escalated to the relevant team for review.",
                                                                   "Waiting on a reply from the customer."]),
                                               created_at=min(t, now)))
            t = min(t, now)
            if status in CLOSED_STATUSES:
                r.resolved_at = t
            r.updated_at = t
            db.session.add_all(hist)
            created += 1
        db.session.add(AuditLog(employee_id=staff[0].id, action="seed.run", entity_type="system",
                                details=f"Seeded {len(customers)} customers, {created} requests"))
        db.session.commit()
        print(f"Seeded {len(staff)} employees, {len(customers)} customers, {created} support requests.")
        print(f"Demo login: admin@{DOMAIN} / manager1@{DOMAIN} / agent1@{DOMAIN}  (password: {DEMO_PASSWORD})")


if __name__ == "__main__":
    main()
