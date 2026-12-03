from datetime import timedelta

from app.extensions import db
from app.models import AIAnalysis, AuditLog, Customer, RequestHistory, SupportRequest
from app.models.base import utcnow

SECURITY_TEXT = ("My account has been accessed by someone else. I received a login notification from an unknown "
                 "location and I can no longer access my account.")


def fresh(model, id_):
    db.session.rollback()
    db.session.expire_all()
    return db.session.get(model, id_)


def create(client, headers, **over):
    body = {"customer_id": over.pop("customer_id", None), "subject": "Printer issue",
            "description": "My printer integration stopped syncing yesterday evening."}
    body.update(over)
    body = {k: v for k, v in body.items() if v is not None}
    return client.post("/api/requests", json=body, headers=headers)


# ---------- creation + AI ----------
def test_create_request_persists_with_analysis_history_and_sla(client, world, a1_h):
    r = create(client, a1_h, customer_id=world.c1_id)
    assert r.status_code == 201
    d = r.get_json()
    assert d["status"] == "New" and d["due_at"] and d["ai_analysis"] and d["assigned_employee_id"] is None
    assert db.session.get(SupportRequest, d["id"]) is not None
    assert db.session.query(AIAnalysis).filter_by(request_id=d["id"]).count() == 1
    h = db.session.query(RequestHistory).filter_by(request_id=d["id"]).all()
    assert [x.event_type for x in h] == ["created"]


def test_create_with_new_customer_creates_and_reuses_by_email(client, world, a1_h):
    nc = {"name": "Brand New", "email": "brand.new@example.com", "phone": "+1-555-9"}
    r1 = create(client, a1_h, new_customer=nc)
    r2 = create(client, a1_h, new_customer=nc)
    assert r1.status_code == r2.status_code == 201
    assert r1.get_json()["customer_id"] == r2.get_json()["customer_id"]
    assert db.session.query(Customer).filter_by(email="brand.new@example.com").count() == 1


def test_demo_security_complaint_is_critical_even_if_llm_says_low(client, world, a1_h, fake_ai):
    # Fake LLM baseline says Low/Other. Business rules must lift it. Nothing is hardcoded to this text.
    r = create(client, a1_h, customer_id=world.c1_id, subject="Account accessed", description=SECURITY_TEXT)
    d = r.get_json()
    a = d["ai_analysis"]
    assert d["priority"] == "Critical" and a["recommended_priority"] == "Critical"
    assert a["recommended_category"] == "Security"
    assert "account_compromise" in a["rules_triggered"]
    assert a["reasoning"] and a["suggested_action"]
    assert d["ai_status"] == "llm+rules"


def test_ai_failure_does_not_block_creation(client, world, a1_h, fake_ai):
    fake_ai.fail = True
    r = create(client, a1_h, customer_id=world.c1_id, subject="Account accessed", description=SECURITY_TEXT)
    d = r.get_json()
    assert r.status_code == 201
    assert d["ai_status"] == "rules_only" and d["ai_error"]
    assert d["priority"] == "Critical"  # deterministic rules still protect known critical cases


def test_ai_failure_generic_complaint_defaults_medium_for_human_review(client, world, a1_h, fake_ai):
    fake_ai.fail = True
    r = create(client, a1_h, customer_id=world.c1_id)
    assert r.status_code == 201 and r.get_json()["priority"] == "Medium"


def test_manual_priority_with_override_reason_is_recorded_separately(client, world, a1_h, fake_ai):
    r = create(client, a1_h, customer_id=world.c1_id, priority="High", override_reason="VIP customer")
    d = r.get_json()
    assert d["priority"] == "High" and d["ai_analysis"]["recommended_priority"] == "Low"
    h = db.session.query(RequestHistory).filter_by(request_id=d["id"]).one()
    assert h.override_reason == "VIP customer"


def test_invalid_ai_output_falls_back_to_rules(client, world, a1_h, fake_ai):
    fake_ai.analysis_override = {"category": "Security", "recommended_priority": "Urgent!!"}
    r = create(client, a1_h, customer_id=world.c1_id)
    assert r.status_code == 201 and r.get_json()["ai_status"] == "rules_only"


def test_create_validation(client, world, a1_h):
    assert create(client, a1_h, customer_id=world.c1_id, description="short").status_code == 422
    assert create(client, a1_h, customer_id=99999).status_code == 404
    assert create(client, a1_h).status_code == 422  # no customer
    assert create(client, a1_h, customer_id=world.c1_id, priority="Urgent").status_code == 422
    assert create(client, a1_h, customer_id=world.c1_id, bogus="x").status_code == 422


# ---------- list / filter / sort / paginate ----------
def ids(resp):
    return [i["id"] for i in resp.get_json()["items"]]


def test_manager_lists_all_with_pagination(client, world, mgr_h):
    r = client.get("/api/requests?per_page=4&page=1", headers=mgr_h).get_json()
    assert r["total"] == 6 and r["pages"] == 2 and len(r["items"]) == 4
    r2 = client.get("/api/requests?per_page=4&page=2", headers=mgr_h).get_json()
    assert len(r2["items"]) == 2
    assert not {i["id"] for i in r["items"]} & {i["id"] for i in r2["items"]}


def test_bad_pagination_params(client, world, mgr_h):
    assert client.get("/api/requests?page=0", headers=mgr_h).status_code == 400
    assert client.get("/api/requests?per_page=abc", headers=mgr_h).status_code == 400


def test_per_page_is_capped(client, world, mgr_h):
    assert client.get("/api/requests?per_page=5000", headers=mgr_h).get_json()["per_page"] == 100


def test_filters(client, world, mgr_h):
    i = world.ids
    assert ids(client.get("/api/requests?priority=Critical", headers=mgr_h)) == [i["t_crit"]]
    assert set(ids(client.get("/api/requests?status=Resolved,Closed", headers=mgr_h))) == {i["t_low_resolved"], i["t_closed"]}
    assert set(ids(client.get("/api/requests?category=Payment%20and%20Billing", headers=mgr_h))) == {i["t_high_overdue"], i["t_closed"]}
    assert ids(client.get("/api/requests?assigned_employee_id=unassigned", headers=mgr_h)) == [i["t_med_unassigned"]]
    assert set(ids(client.get(f"/api/requests?assigned_employee_id={world.emp_ids['agent2']}", headers=mgr_h))) == {
        i["t_other_agent"], i["t_closed"]}
    assert ids(client.get("/api/requests?overdue=true", headers=mgr_h)) == [i["t_high_overdue"]]
    assert ids(client.get(f"/api/requests?customer_id={world.c2_id}&unresolved=true&sort_by=id&order=asc", headers=mgr_h)) == [
        i["t_med_unassigned"], i["t_other_agent"]]


def test_search_by_text_customer_and_id(client, world, mgr_h):
    assert ids(client.get("/api/requests?q=hacked", headers=mgr_h)) == [world.ids["t_crit"]]
    assert set(ids(client.get("/api/requests?q=Cust%20Two", headers=mgr_h))) == {
        world.ids[k] for k in ("t_med_unassigned", "t_other_agent", "t_closed")}
    assert ids(client.get(f"/api/requests?q=%23{world.ids['t_crit']}", headers=mgr_h)) == [world.ids["t_crit"]]
    assert ids(client.get("/api/requests?q=%25", headers=mgr_h)) == []  # wildcard chars are escaped


def test_sort_by_priority_and_date(client, world, mgr_h):
    pr = [i["priority"] for i in client.get("/api/requests?sort_by=priority&order=desc", headers=mgr_h).get_json()["items"]]
    assert pr[0] == "Critical" and pr[-1] == "Low"
    asc = [i["priority"] for i in client.get("/api/requests?sort_by=priority&order=asc", headers=mgr_h).get_json()["items"]]
    assert asc[0] == "Low"
    newest = ids(client.get("/api/requests?sort_by=created_at&order=desc", headers=mgr_h))[0]
    assert newest == world.ids["t_crit"]  # fixture: t_crit is the most recently created (2h ago)
    assert client.get("/api/requests?sort_by=password", headers=mgr_h).status_code == 400


def test_agent_only_sees_own_and_unassigned(client, world, a1_h):
    got = set(ids(client.get("/api/requests?per_page=50", headers=a1_h)))
    i = world.ids
    assert got == {i["t_crit"], i["t_high_overdue"], i["t_med_unassigned"], i["t_low_resolved"]}
    assert i["t_other_agent"] not in got


def test_agent_cannot_open_other_agents_ticket(client, world, a1_h):
    assert client.get(f"/api/requests/{world.ids['t_other_agent']}", headers=a1_h).status_code == 404
    assert client.get(f"/api/requests/{world.ids['t_other_agent']}/history", headers=a1_h).status_code == 404


def test_get_ticket_detail_contains_required_fields(client, world, mgr_h):
    d = client.get(f"/api/requests/{world.ids['t_crit']}", headers=mgr_h).get_json()
    for k in ("customer", "description", "priority", "status", "due_at", "created_at", "updated_at", "is_overdue"):
        assert k in d


# ---------- status ----------
def test_status_update_records_history_and_audit(client, world, a1_h):
    tid = world.ids["t_crit"]
    r = client.patch(f"/api/requests/{tid}/status", json={"status": "Waiting for Customer", "comment": "asked for logs"}, headers=a1_h)
    assert r.status_code == 200 and r.get_json()["status"] == "Waiting for Customer"
    h = client.get(f"/api/requests/{tid}/history", headers=a1_h).get_json()["items"]
    assert h[0]["event_type"] == "status_change" and h[0]["previous_status"] == "In Progress"
    assert h[0]["new_status"] == "Waiting for Customer" and h[0]["comment"] == "asked for logs"
    assert db.session.query(AuditLog).filter_by(action="request.status", entity_id=tid).count() == 1


def test_resolving_sets_resolved_at_and_reopening_clears_it(client, world, a1_h):
    tid = world.ids["t_crit"]
    client.patch(f"/api/requests/{tid}/status", json={"status": "Resolved"}, headers=a1_h)
    assert fresh(SupportRequest, tid).resolved_at is not None
    client.patch(f"/api/requests/{tid}/status", json={"status": "In Progress"}, headers=a1_h)
    assert fresh(SupportRequest, tid).resolved_at is None


def test_priority_and_status_are_independent(client, world, a1_h):
    tid = world.ids["t_crit"]
    d = client.patch(f"/api/requests/{tid}/status", json={"status": "In Progress"}, headers=a1_h).get_json()
    assert d["priority"] == "Critical" and d["status"] == "In Progress"


def test_invalid_status_rejected(client, world, a1_h):
    r = client.patch(f"/api/requests/{world.ids['t_crit']}/status", json={"status": "Done"}, headers=a1_h)
    assert r.status_code == 422


def test_agent_cannot_change_status_of_unassigned_ticket(client, world, a1_h):
    r = client.patch(f"/api/requests/{world.ids['t_med_unassigned']}/status", json={"status": "In Progress"}, headers=a1_h)
    assert r.status_code == 403


def test_cannot_set_assigned_without_assignee(client, world, mgr_h):
    r = client.patch(f"/api/requests/{world.ids['t_med_unassigned']}/status", json={"status": "Assigned"}, headers=mgr_h)
    assert r.status_code == 422


# ---------- priority ----------
def test_manager_priority_override_keeps_ai_recommendation_separate(client, world, mgr_h, a1_h, fake_ai):
    tid = create(client, a1_h, customer_id=world.c1_id).get_json()["id"]  # AI recommends Low
    r = client.patch(f"/api/requests/{tid}/priority", json={"priority": "High", "reason": "Customer is on SLA plan"}, headers=mgr_h)
    d = r.get_json()
    assert r.status_code == 200 and d["priority"] == "High" and d["ai_analysis"]["recommended_priority"] == "Low"
    h = db.session.query(RequestHistory).filter_by(request_id=tid, event_type="priority_change").one()
    assert (h.previous_priority, h.new_priority, h.override_reason) == ("Low", "High", "Customer is on SLA plan")


def test_priority_change_recomputes_due_date(client, world, mgr_h):
    tid = world.ids["t_med_unassigned"]
    before = fresh(SupportRequest, tid).due_at
    client.patch(f"/api/requests/{tid}/priority", json={"priority": "Critical"}, headers=mgr_h)
    after = fresh(SupportRequest, tid)
    assert after.due_at < before and after.due_at == after.created_at + timedelta(hours=4)


def test_agent_cannot_change_priority(client, world, a1_h):
    r = client.patch(f"/api/requests/{world.ids['t_crit']}/priority", json={"priority": "Low"}, headers=a1_h)
    assert r.status_code == 403 and fresh(SupportRequest, world.ids["t_crit"]).priority == "Critical"


# ---------- assignment / escalation / comments / edit ----------
def test_manager_assigns_ticket_and_status_moves_to_assigned(client, world, mgr_h):
    tid = world.ids["t_med_unassigned"]
    r = client.patch(f"/api/requests/{tid}/assign", json={"employee_id": world.emp_ids["agent2"]}, headers=mgr_h)
    d = r.get_json()
    assert r.status_code == 200 and d["assigned_employee_id"] == world.emp_ids["agent2"] and d["status"] == "Assigned"
    h = db.session.query(RequestHistory).filter_by(request_id=tid, event_type="assignment").one()
    assert h.new_assignee_id == world.emp_ids["agent2"]


def test_assign_to_inactive_or_missing_employee_fails(client, world, mgr_h):
    tid = world.ids["t_med_unassigned"]
    assert client.patch(f"/api/requests/{tid}/assign", json={"employee_id": world.inactive.id}, headers=mgr_h).status_code == 404
    assert client.patch(f"/api/requests/{tid}/assign", json={"employee_id": 99999}, headers=mgr_h).status_code == 404


def test_agent_can_claim_unassigned_but_not_assign_others(client, world, a1_h):
    tid = world.ids["t_med_unassigned"]
    assert client.patch(f"/api/requests/{tid}/assign", json={"employee_id": world.emp_ids["agent2"]}, headers=a1_h).status_code == 403
    assert client.patch(f"/api/requests/{tid}/assign", json={"employee_id": world.emp_ids["agent1"]}, headers=a1_h).status_code == 200


def test_agent_cannot_reassign_ticket_already_assigned(client, world, a1_h):
    tid = world.ids["t_crit"]
    assert client.patch(f"/api/requests/{tid}/assign", json={"employee_id": world.emp_ids["agent1"]}, headers=a1_h).status_code == 403
    assert client.patch(f"/api/requests/{tid}/assign", json={"employee_id": None}, headers=a1_h).status_code == 403


def test_comment_added_and_visible_in_history(client, world, a1_h):
    tid = world.ids["t_crit"]
    r = client.post(f"/api/requests/{tid}/comments", json={"comment": "Called customer"}, headers=a1_h)
    assert r.status_code == 201 and r.get_json()["comment"] == "Called customer"
    items = client.get(f"/api/requests/{tid}/history", headers=a1_h).get_json()["items"]
    assert items[0]["event_type"] == "comment" and items[0]["updated_by_name"] == "Agent One"
    assert client.post(f"/api/requests/{tid}/comments", json={"comment": ""}, headers=a1_h).status_code == 422


def test_history_is_newest_first_and_complete(client, world, a1_h):
    tid = world.ids["t_crit"]
    client.patch(f"/api/requests/{tid}/status", json={"status": "Resolved"}, headers=a1_h)
    client.post(f"/api/requests/{tid}/comments", json={"comment": "done"}, headers=a1_h)
    types = [h["event_type"] for h in client.get(f"/api/requests/{tid}/history", headers=a1_h).get_json()["items"]]
    assert types == ["comment", "status_change", "created"]


def test_escalation_manager_only(client, world, mgr_h, a1_h):
    tid = world.ids["t_med_unassigned"]
    assert client.post(f"/api/requests/{tid}/escalate", json={}, headers=a1_h).status_code == 403
    d = client.post(f"/api/requests/{tid}/escalate", json={"reason": "VIP"}, headers=mgr_h).get_json()
    assert d["escalated"] is True and d["priority"] == "Critical"


def test_edit_fields_assignee_only(client, world, a1_h, a2_h):
    tid = world.ids["t_crit"]
    r = client.put(f"/api/requests/{tid}", json={"subject": "Account hacked (updated)"}, headers=a1_h)
    assert r.status_code == 200 and r.get_json()["subject"] == "Account hacked (updated)"
    assert client.put(f"/api/requests/{tid}", json={"subject": "hijack attempt"}, headers=a2_h).status_code == 404
    assert client.put(f"/api/requests/{tid}", json={"priority": "Low"}, headers=a1_h).status_code == 422  # extra field forbidden


def test_overdue_flag_and_updated_at_changes(client, world, mgr_h):
    d = client.get(f"/api/requests/{world.ids['t_high_overdue']}", headers=mgr_h).get_json()
    assert d["is_overdue"] is True
    before = fresh(SupportRequest, world.ids["t_crit"]).updated_at
    client.post(f"/api/requests/{world.ids['t_crit']}/comments", json={"comment": "x"}, headers=mgr_h)
    assert fresh(SupportRequest, world.ids["t_crit"]).updated_at >= before
    assert utcnow() > before
