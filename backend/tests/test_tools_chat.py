import json

import pytest

from app.ai import tools
from app.extensions import db
from app.models import Employee, SupportRequest

from .conftest import make_ticket


def user(world, key):
    return db.session.get(Employee, world.emp_ids[key])


def tids(result):
    return [t["id"] for t in result["tickets"]]


# ---------- tool layer: allowlist + argument validation ----------
def test_unknown_tool_is_rejected(world):
    r = tools.execute_tool(user(world, "manager"), "run_sql", {"query": "DROP TABLE support_requests"})
    assert "error" in r and "Unknown tool" in r["error"]
    assert db.session.query(SupportRequest).count() == 6


@pytest.mark.parametrize("name,args", [
    ("get_ticket_details", {"ticket_id": -1}),
    ("get_ticket_details", {"ticket_id": "1; DROP TABLE employees"}),
    ("get_ticket_details", {}),
    ("get_customer_history", {"customer_id": 0}),
    ("get_requests_by_category", {"category": "x'; DROP TABLE customers; --"}),
    ("get_requests_by_status", {"status": "Deleted"}),
    ("get_urgent_requests", {"limit": 100}),
    ("get_urgent_requests", {"sql": "SELECT * FROM employees"}),  # extra args are forbidden
    ("get_dashboard_statistics", {"anything": 1}),
])
def test_invalid_arguments_are_rejected(world, name, args):
    r = tools.execute_tool(user(world, "manager"), name, args)
    assert "error" in r and r["error"].startswith("Invalid arguments")


def test_allowlist_contains_only_read_tools():
    assert set(tools.TOOLS) == {
        "get_urgent_requests", "get_unresolved_requests", "get_overdue_requests", "get_requests_by_category",
        "get_requests_by_status", "get_ticket_details", "get_customer_history", "get_dashboard_statistics",
        "get_customers_with_most_unresolved", "get_sla_risk_requests"}
    assert all(s["name"].startswith("get_") for s in tools.tool_specs())


# ---------- tools return real seeded records ----------
def test_urgent_requests_are_real_open_critical_and_high(world):
    r = tools.execute_tool(user(world, "manager"), "get_urgent_requests", {})
    assert tids(r) == [world.ids["t_crit"], world.ids["t_high_overdue"]] and r["total_matching"] == 2
    assert {t["priority"] for t in r["tickets"]} == {"Critical", "High"}


def test_unresolved_for_customer(world):
    r = tools.execute_tool(user(world, "manager"), "get_unresolved_requests", {"customer_id": world.c1_id})
    assert set(tids(r)) == {world.ids["t_crit"], world.ids["t_high_overdue"]}
    assert all(t["customer_id"] == world.c1_id for t in r["tickets"])


def test_unresolved_for_missing_customer_says_so(world):
    r = tools.execute_tool(user(world, "manager"), "get_unresolved_requests", {"customer_id": 99999})
    assert "does not exist" in r["error"]


def test_overdue_category_status_tools(world):
    m = user(world, "manager")
    assert tids(tools.execute_tool(m, "get_overdue_requests", {})) == [world.ids["t_high_overdue"]]
    assert tids(tools.execute_tool(m, "get_requests_by_category", {"category": "Payment and Billing"})) == [world.ids["t_high_overdue"]]
    both = tools.execute_tool(m, "get_requests_by_category", {"category": "Payment and Billing", "unresolved_only": False})
    assert set(tids(both)) == {world.ids["t_high_overdue"], world.ids["t_closed"]}
    assert tids(tools.execute_tool(m, "get_requests_by_status", {"status": "Resolved"})) == [world.ids["t_low_resolved"]]


def test_empty_result_is_explicit(world):
    r = tools.execute_tool(user(world, "manager"), "get_requests_by_status", {"status": "Waiting for Customer"})
    assert r["tickets"] == [] and r["total_matching"] == 0


def test_ticket_details_and_history(world):
    r = tools.execute_tool(user(world, "manager"), "get_ticket_details", {"ticket_id": world.ids["t_crit"]})["ticket"]
    assert r["subject"] == "Account hacked" and r["history"][0]["event"] == "created"
    assert "not found" in tools.execute_tool(user(world, "manager"), "get_ticket_details", {"ticket_id": 99999})["error"]


def test_customer_history_tool(world):
    r = tools.execute_tool(user(world, "manager"), "get_customer_history", {"customer_id": world.c1_id})
    assert r["customer"]["customer_id"] == world.c1_id and r["total_matching"] == 3 and r["unresolved_count"] == 2


def test_dashboard_statistics_tool_matches_dashboard(world):
    r = tools.execute_tool(user(world, "manager"), "get_dashboard_statistics", {})
    assert r["statistics"]["total"] == 6 and r["statistics"]["unresolved"] == 4
    assert r["by_category"]["Payment and Billing"] == 2


def test_customers_with_most_unresolved(world):
    make_ticket(world.c2, "More", "Low", "New", "Other")
    db.session.commit()
    r = tools.execute_tool(user(world, "manager"), "get_customers_with_most_unresolved", {})
    assert r["customers"][0]["customer_id"] == world.c2_id and r["customers"][0]["unresolved"] == 3


def test_results_are_capped_and_flag_truncation(world, app):
    for i in range(30):
        make_ticket(world.c2, f"Bulk {i}", "Low", "New", "Other")
    db.session.commit()
    r = tools.execute_tool(user(world, "manager"), "get_unresolved_requests", {"customer_id": world.c2_id, "limit": 25})
    assert r["returned"] == 25 and r["total_matching"] == 32 and r["truncated"] is True


def test_tool_output_has_no_sensitive_fields(world):
    m = user(world, "manager")
    blob = json.dumps([tools.execute_tool(m, "get_customer_history", {"customer_id": world.c1_id}),
                       tools.execute_tool(m, "get_ticket_details", {"ticket_id": world.ids["t_crit"]}),
                       tools.execute_tool(m, "get_urgent_requests", {})])
    for secret in ("@example.com", "@t.example", "555-", "password", "hash", "scrypt"):
        assert secret not in blob.lower()


# ---------- permissions are enforced inside tools ----------
def test_agent_tools_only_return_visible_tickets(world):
    a2 = user(world, "agent2")
    r = tools.execute_tool(a2, "get_urgent_requests", {})
    assert r["tickets"] == []  # the Critical/High tickets belong to agent1
    a1 = user(world, "agent1")
    assert set(tids(tools.execute_tool(a1, "get_urgent_requests", {}))) == {world.ids["t_crit"], world.ids["t_high_overdue"]}


def test_agent_cannot_read_other_agents_ticket_via_tool(world):
    r = tools.execute_tool(user(world, "agent1"), "get_ticket_details", {"ticket_id": world.ids["t_other_agent"]})
    assert "error" in r and "subject" not in json.dumps(r)


def test_agent_statistics_are_scoped(world):
    r = tools.execute_tool(user(world, "agent1"), "get_dashboard_statistics", {})
    assert r["statistics"]["total"] == 4


# ---------- chat endpoint (fake provider routes questions to real tools) ----------
def chat(client, headers, message, history=None):
    return client.post("/api/ai/chat", headers=headers, json={"message": message, "history": history or []})


def test_chat_requires_auth(client, world):
    assert client.post("/api/ai/chat", json={"message": "hi"}).status_code == 401


def test_chat_urgent_answer_comes_from_database(client, world, mgr_h):
    r = chat(client, mgr_h, "Which requests are urgent right now?")
    d = r.get_json()
    assert r.status_code == 200 and d["tool_calls"][0]["name"] == "get_urgent_requests"
    assert f"#{world.ids['t_crit']}" in d["answer"] and f"#{world.ids['t_high_overdue']}" in d["answer"]
    assert f"#{world.ids['t_low_resolved']}" not in d["answer"]  # resolved tickets are not "urgent"
    assert f"#{world.ids['t_med_unassigned']}" not in d["answer"]  # Medium priority is not urgent
    assert "Critical" in d["answer"] and "In Progress" in d["answer"]


def test_chat_customer_unresolved_problems(client, world, mgr_h):
    d = chat(client, mgr_h, f"What are the unresolved problems for customer ID {world.c1_id}?").get_json()
    assert d["tool_calls"][0] == {"name": "get_unresolved_requests", "args": {"customer_id": world.c1_id}, "ok": True}
    assert f"#{world.ids['t_crit']}" in d["answer"] and f"#{world.ids['t_low_resolved']}" not in d["answer"]


def test_chat_overdue_and_billing_and_workload(client, world, mgr_h):
    assert f"#{world.ids['t_high_overdue']}" in chat(client, mgr_h, "Which tickets are overdue?").get_json()["answer"]
    bill = chat(client, mgr_h, "Show all unresolved billing issues").get_json()
    assert bill["tool_calls"][0]["name"] == "get_requests_by_category" and f"#{world.ids['t_high_overdue']}" in bill["answer"]
    wl = chat(client, mgr_h, "Summarise the current support workload").get_json()
    assert "total: 6" in wl["answer"]


def test_chat_reports_no_results_plainly(client, world, mgr_h):
    d = chat(client, mgr_h, "What are the unresolved problems for customer ID 99999?").get_json()
    assert "does not exist" in d["answer"]


def test_chat_cannot_bypass_permissions(client, world, a2_h):
    d = chat(client, a2_h, f"Show ticket {world.ids['t_crit']}").get_json()
    assert "not found or you do not have access" in d["answer"] and "Account hacked" not in d["answer"]
    urgent = chat(client, a2_h, "Which requests are urgent right now?").get_json()
    assert f"#{world.ids['t_crit']}" not in urgent["answer"] and "No matching tickets" in urgent["answer"]


def test_chat_model_requesting_forbidden_tool_is_contained(client, world, mgr_h, fake_ai):
    fake_ai.scripted_calls = [("run_sql", {"query": "SELECT password_hash FROM employees"})]
    d = chat(client, mgr_h, "anything").get_json()
    assert "Unknown tool" in d["answer"] and d["tool_calls"][0]["ok"] is False and "scrypt" not in d["answer"]


def test_chat_provider_failure_is_clean_503_and_app_still_works(client, world, mgr_h, fake_ai):
    fake_ai.fail = True
    r = chat(client, mgr_h, "Which requests are urgent right now?")
    assert r.status_code == 503 and r.get_json()["error"]["code"] == "ai_unavailable"
    assert client.get("/api/requests", headers=mgr_h).status_code == 200
    assert client.get("/api/dashboard/stats", headers=mgr_h).status_code == 200


def test_chat_input_validation(client, world, mgr_h):
    assert chat(client, mgr_h, "").status_code == 422
    assert chat(client, mgr_h, "x" * 2001).status_code == 422
    assert client.post("/api/ai/chat", headers=mgr_h, json={"message": "hi", "history": [{"role": "system", "content": "x"}]}).status_code == 422
    assert client.post("/api/ai/chat", headers=mgr_h, json={"message": "hi", "extra": 1}).status_code == 422
    assert chat(client, mgr_h, "hi", history=[{"role": "user", "content": "a"}] * 21).status_code == 422


def test_chat_is_audited_without_message_content(client, world, mgr_h):
    from app.models import AuditLog
    chat(client, mgr_h, "Which requests are urgent right now?")
    db.session.expire_all()
    row = db.session.query(AuditLog).filter_by(action="ai.chat").one()
    assert "get_urgent_requests" in row.details and "urgent right now" not in row.details
