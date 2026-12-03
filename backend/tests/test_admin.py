from app.extensions import db
from app.models import AuditLog, Employee, SLARule, SupportRequest

from .conftest import PASSWORD

NEW = {"name": "New Agent", "email": "new.agent@t.example", "password": "LongEnough1!", "role": "agent"}


def test_employee_directory_hides_emails_from_non_admins(client, world, a1_h, admin_h):
    items = client.get("/api/employees", headers=a1_h).get_json()["items"]
    assert items and all("email" not in i for i in items) and all(i["is_active"] for i in items)
    admin_items = client.get("/api/employees", headers=admin_h).get_json()["items"]
    assert all("email" in i for i in admin_items) and any(not i["is_active"] for i in admin_items)


def test_only_admin_can_create_employees(client, world, admin_h, mgr_h, a1_h):
    assert client.post("/api/employees", json=NEW, headers=a1_h).status_code == 403
    assert client.post("/api/employees", json=NEW, headers=mgr_h).status_code == 403
    r = client.post("/api/employees", json=NEW, headers=admin_h)
    assert r.status_code == 201 and "password" not in r.get_json() and "password_hash" not in r.get_json()
    e = db.session.query(Employee).filter_by(email=NEW["email"]).one()
    assert e.password_hash != NEW["password"] and e.check_password(NEW["password"])


def test_new_employee_can_log_in(client, world, admin_h):
    client.post("/api/employees", json=NEW, headers=admin_h)
    assert client.post("/api/auth/login", json={"email": NEW["email"], "password": NEW["password"]}).status_code == 200


def test_duplicate_email_and_validation(client, world, admin_h):
    assert client.post("/api/employees", json={**NEW, "email": "agent1@t.example"}, headers=admin_h).status_code == 409
    assert client.post("/api/employees", json={**NEW, "password": "short"}, headers=admin_h).status_code == 422
    assert client.post("/api/employees", json={**NEW, "role": "superuser"}, headers=admin_h).status_code == 422
    assert client.post("/api/employees", json={**NEW, "department_id": 9999}, headers=admin_h).status_code == 404


def test_admin_updates_role_and_deactivates(client, world, admin_h):
    eid = world.emp_ids["agent2"]
    r = client.put(f"/api/employees/{eid}", json={"role": "manager", "is_active": False}, headers=admin_h)
    assert r.status_code == 200 and r.get_json()["role"] == "manager" and r.get_json()["is_active"] is False
    assert client.post("/api/auth/login", json={"email": "agent2@t.example", "password": PASSWORD}).status_code == 401


def test_admin_password_reset(client, world, admin_h):
    eid = world.emp_ids["agent2"]
    client.put(f"/api/employees/{eid}", json={"password": "BrandNewPass1!"}, headers=admin_h)
    assert client.post("/api/auth/login", json={"email": "agent2@t.example", "password": "BrandNewPass1!"}).status_code == 200


def test_admin_cannot_lock_themselves_out(client, world, admin_h):
    me = world.emp_ids["admin"]
    assert client.put(f"/api/employees/{me}", json={"is_active": False}, headers=admin_h).status_code == 422
    assert client.put(f"/api/employees/{me}", json={"role": "agent"}, headers=admin_h).status_code == 422
    assert client.put("/api/employees/99999", json={"name": "x"}, headers=admin_h).status_code == 404


def test_update_employee_forbidden_for_others(client, world, mgr_h, a1_h):
    eid = world.emp_ids["agent2"]
    assert client.put(f"/api/employees/{eid}", json={"role": "admin"}, headers=a1_h).status_code == 403  # no self-service escalation
    assert client.put(f"/api/employees/{eid}", json={"role": "admin"}, headers=mgr_h).status_code == 403


def test_sla_rules_visible_to_all_editable_by_admin_only(client, world, a1_h, mgr_h, admin_h):
    assert len(client.get("/api/sla-rules", headers=a1_h).get_json()["items"]) == 4
    body = {"resolve_hours": 2, "warn_hours": 1}
    assert client.put("/api/sla-rules/Critical", json=body, headers=mgr_h).status_code == 403
    assert client.put("/api/sla-rules/Critical", json=body, headers=admin_h).status_code == 200
    assert db.session.query(SLARule).filter_by(priority="Critical").one().resolve_hours == 2
    assert client.put("/api/sla-rules/Nope", json=body, headers=admin_h).status_code == 404
    assert client.put("/api/sla-rules/Critical", json={"resolve_hours": 0, "warn_hours": 1}, headers=admin_h).status_code == 422


def test_configured_sla_drives_new_ticket_due_date(client, world, admin_h, a1_h):
    client.put("/api/sla-rules/Medium", json={"resolve_hours": 10, "warn_hours": 1}, headers=admin_h)
    r = client.post("/api/requests", headers=a1_h, json={"customer_id": world.c1_id, "subject": "Hello there",
                    "description": "A plain question about my invoice layout.", "priority": "Medium"}).get_json()
    t = db.session.get(SupportRequest, r["id"])
    assert (t.due_at - t.created_at).total_seconds() == 10 * 3600


def test_sla_recalculate_updates_open_tickets(client, world, admin_h):
    client.put("/api/sla-rules/Medium?recalculate=true", json={"resolve_hours": 1, "warn_hours": 0}, headers=admin_h)
    db.session.expire_all()
    t = db.session.get(SupportRequest, world.ids["t_med_unassigned"])
    assert (t.due_at - t.created_at).total_seconds() == 3600
    closed = db.session.get(SupportRequest, world.ids["t_closed"])
    assert (closed.due_at - closed.created_at).total_seconds() != 3600  # closed tickets untouched


def test_audit_logs_admin_only_and_record_actions(client, world, admin_h, mgr_h):
    client.patch(f"/api/requests/{world.ids['t_crit']}/priority", json={"priority": "High", "reason": "r"}, headers=mgr_h)
    assert client.get("/api/audit-logs", headers=mgr_h).status_code == 403
    items = client.get("/api/audit-logs?action=request.priority", headers=admin_h).get_json()["items"]
    assert len(items) == 1 and items[0]["entity_id"] == world.ids["t_crit"] and items[0]["employee_name"] == "Manager M"
    assert db.session.query(AuditLog).count() >= 1


def test_settings_never_expose_api_key(client, world, admin_h, mgr_h, app):
    app.config["AI_API_KEY"] = "sk-super-secret-key"
    try:
        r = client.get("/api/settings", headers=admin_h)
        assert r.status_code == 200 and "sk-super-secret-key" not in r.get_data(as_text=True)
        assert r.get_json()["ai_key_configured"] is True
        assert client.get("/api/settings", headers=mgr_h).status_code == 403
    finally:
        app.config["AI_API_KEY"] = ""


def test_departments_listed(client, world, a1_h):
    assert [d["name"] for d in client.get("/api/departments", headers=a1_h).get_json()["items"]] == ["Support"]
