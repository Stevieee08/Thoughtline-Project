from app.extensions import db

from .conftest import make_ticket


def test_customer_list_counts_from_database(client, world, mgr_h):
    r = client.get("/api/customers", headers=mgr_h).get_json()
    by_id = {c["id"]: c for c in r["items"]}
    c1, c2 = by_id[world.c1_id], by_id[world.c2_id]
    assert (c1["total_requests"], c1["open_requests"], c1["resolved_requests"]) == (3, 2, 1)
    assert (c2["total_requests"], c2["open_requests"], c2["resolved_requests"]) == (3, 2, 1)
    assert c1["latest_complaint_at"] and c1["email"] == "c1@example.com"


def test_customer_list_search_and_pagination(client, world, mgr_h):
    assert [c["id"] for c in client.get("/api/customers?q=Cust%20One", headers=mgr_h).get_json()["items"]] == [world.c1_id]
    assert next(iter(client.get(f"/api/customers?q={world.c2_id}", headers=mgr_h).get_json()["items"]))["id"] == world.c2_id
    r = client.get("/api/customers?per_page=1&page=2", headers=mgr_h).get_json()
    assert r["total"] == 2 and len(r["items"]) == 1 and r["pages"] == 2


def test_customer_counts_respect_agent_visibility(client, world, a1_h):
    c2 = next(c for c in client.get("/api/customers", headers=a1_h).get_json()["items"] if c["id"] == world.c2_id)
    assert c2["total_requests"] == 1  # agent1 only sees the unassigned one


def test_customer_detail_profile_open_resolved_and_repeats(client, world, mgr_h):
    make_ticket(world.c1, "Billing again", "High", "New", "Payment and Billing")
    db.session.commit()
    d = client.get(f"/api/customers/{world.c1_id}", headers=mgr_h).get_json()
    assert d["name"] == "Cust One" and d["email"] == "c1@example.com"
    assert {t["id"] for t in d["open_complaints"]} >= {world.ids["t_crit"], world.ids["t_high_overdue"]}
    assert [t["id"] for t in d["recently_resolved"]] == [world.ids["t_low_resolved"]]
    assert d["repeated_categories"] == [{"category": "Payment and Billing", "count": 2}]


def test_customer_not_found(client, world, mgr_h):
    assert client.get("/api/customers/99999", headers=mgr_h).status_code == 404
    assert client.get("/api/customers/99999/requests", headers=mgr_h).status_code == 404


def test_customer_requests_paginated_newest_first(client, world, mgr_h):
    r = client.get(f"/api/customers/{world.c1_id}/requests?per_page=2", headers=mgr_h).get_json()
    assert r["total"] == 3 and len(r["items"]) == 2 and r["items"][0]["id"] == world.ids["t_crit"]


def test_customers_require_auth(client, world):
    assert client.get("/api/customers").status_code == 401


# ---------- dashboard ----------
def test_dashboard_stats_match_database(client, world, mgr_h):
    s = client.get("/api/dashboard/stats", headers=mgr_h).get_json()
    assert s["total"] == 6 and s["new"] == 1 and s["critical"] == 1 and s["high"] == 1
    assert s["in_progress"] == 2 and s["unresolved"] == 4 and s["overdue"] == 1
    assert s["resolved"] == 2 and s["unassigned"] == 1


def test_dashboard_distributions(client, world, mgr_h):
    pr = {i["name"]: i["count"] for i in client.get("/api/dashboard/priority-distribution", headers=mgr_h).get_json()["items"]}
    assert pr == {"Critical": 1, "High": 1, "Medium": 3, "Low": 1}
    st = {i["name"]: i["count"] for i in client.get("/api/dashboard/status-distribution", headers=mgr_h).get_json()["items"]}
    assert st["In Progress"] == 2 and st["Closed"] == 1 and st["Waiting for Customer"] == 0
    cat = {i["name"]: i["count"] for i in client.get("/api/dashboard/category-distribution", headers=mgr_h).get_json()["items"]}
    assert cat["Payment and Billing"] == 2 and sum(cat.values()) == 6


def test_dashboard_reflects_changes(client, world, mgr_h):
    client.patch(f"/api/requests/{world.ids['t_crit']}/status", json={"status": "Resolved"}, headers=mgr_h)
    s = client.get("/api/dashboard/stats", headers=mgr_h).get_json()
    assert s["unresolved"] == 3 and s["resolved"] == 3 and s["critical"] == 0
    client.patch(f"/api/requests/{world.ids['t_med_unassigned']}/assign", json={"employee_id": world.emp_ids["agent1"]}, headers=mgr_h)
    assert client.get("/api/dashboard/stats", headers=mgr_h).get_json()["unassigned"] == 0


def test_dashboard_lists(client, world, mgr_h):
    att = client.get("/api/dashboard/attention", headers=mgr_h).get_json()["items"]
    assert [t["id"] for t in att] == [world.ids["t_crit"], world.ids["t_high_overdue"]]
    od = client.get("/api/dashboard/overdue", headers=mgr_h).get_json()["items"]
    assert [t["id"] for t in od] == [world.ids["t_high_overdue"]]
    assert len(client.get("/api/dashboard/recent-requests", headers=mgr_h).get_json()["items"]) == 6
    assert len(client.get("/api/dashboard/recently-updated", headers=mgr_h).get_json()["items"]) == 6


def test_dashboard_is_scoped_for_agents(client, world, a1_h):
    s = client.get("/api/dashboard/stats", headers=a1_h).get_json()
    assert s["total"] == 4 and s["unresolved"] == 3 and s["in_progress"] == 1


def test_workload_manager_only(client, world, mgr_h, a1_h):
    assert client.get("/api/dashboard/workload", headers=a1_h).status_code == 403
    w = {x["name"]: x for x in client.get("/api/dashboard/workload", headers=mgr_h).get_json()["items"]}
    assert w["Agent One"]["open"] == 2 and w["Agent One"]["overdue"] == 1 and w["Agent Two"]["open"] == 1
    assert "Gone G" not in w  # inactive employees excluded


def test_approaching_due_counts_tickets_inside_warning_window(client, world, mgr_h):
    # Critical SLA 4h, warn 1h: created 3.5h ago => due in 30 min => approaching
    make_ticket(world.c1, "Almost late", "Critical", "In Progress", "Technical Issue", world.agent1, hours_ago=3.5)
    db.session.commit()
    assert client.get("/api/dashboard/stats", headers=mgr_h).get_json()["approaching_due"] == 1
