"""Benchmark harness: measures end-to-end API latency (Flask test client, no network), SQL statements per
request (N+1 detector) and EXPLAIN plans, against the synthetic *_perf database.

Latency is measured in-process on one machine with a warm cache: it is a regression signal for query
shape, NOT a statement about production capacity.
"""
import ctypes
import os
import platform
import statistics
import sys
import time
from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import event, text

from app import create_app
from app.config import PerfConfig
from app.extensions import db
from app.models import Employee
from app.models.base import utcnow
from app.services.auth_service import create_token


def make_app():
    return create_app(PerfConfig)


def _ram_gb():
    try:
        class MS(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong), ("m", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                        ("a", ctypes.c_ulonglong), ("b", ctypes.c_ulonglong), ("c", ctypes.c_ulonglong),
                        ("d", ctypes.c_ulonglong), ("e", ctypes.c_ulonglong), ("f", ctypes.c_ulonglong)]
        s = MS()
        s.l = ctypes.sizeof(MS)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        return round(s.total / 2**30, 1)
    except Exception:  # noqa: BLE001 - best effort, non-Windows or restricted
        try:
            return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
        except Exception:  # noqa: BLE001
            return None


def environment():
    v = lambda q: db.session.execute(text(q)).scalar()  # noqa: E731
    return {
        "os": platform.platform(), "cpu": platform.processor() or platform.machine(), "logical_cpus": os.cpu_count(),
        "ram_gb": _ram_gb(), "python": sys.version.split()[0],
        "mysql_version": v("SELECT VERSION()"),
        "innodb_buffer_pool_mb": int(v("SELECT @@innodb_buffer_pool_size") // 2**20),
        "ft_min_token_size": v("SELECT @@innodb_ft_min_token_size"),
        "tickets": v("SELECT COUNT(*) FROM support_requests"), "customers": v("SELECT COUNT(*) FROM customers"),
        "history_rows": v("SELECT COUNT(*) FROM request_history"),
        "topology": "MySQL and benchmark client on the same machine, in-process Flask test client, warm cache",
    }


class QueryCounter:
    def __init__(self):
        self.n = 0

    def __enter__(self):
        event.listen(db.engine, "before_cursor_execute", self._cb)
        return self

    def __exit__(self, *a):
        event.remove(db.engine, "before_cursor_execute", self._cb)

    def _cb(self, *a, **k):
        self.n += 1


def facts():
    """Pick representative parameters from the data itself (deterministic for a given dataset)."""
    q = lambda s: db.session.execute(text(s)).all()  # noqa: E731
    heavy_cust = q("SELECT customer_id FROM support_requests GROUP BY customer_id ORDER BY COUNT(*) DESC, customer_id LIMIT 1")[0][0]
    cust_name = q("SELECT name FROM customers WHERE id = %d" % heavy_cust)[0][0]  # noqa: UP031 - int from our own query
    busy_agent = q("SELECT e.id FROM employees e JOIN support_requests r ON r.assigned_employee_id=e.id "
                   "WHERE e.role='agent' AND r.status IN ('New','Assigned','In Progress','Waiting for Customer') "
                   "GROUP BY e.id ORDER BY COUNT(*) DESC, e.id LIMIT 1")[0][0]
    total = q("SELECT COUNT(*) FROM support_requests")[0][0]
    return {"heavy_customer": heavy_cust, "customer_name": cust_name, "busy_agent": busy_agent, "total": total,
            "admin": q("SELECT id FROM employees WHERE role='admin' ORDER BY id LIMIT 1")[0][0],
            "manager": q("SELECT id FROM employees WHERE role='manager' ORDER BY id LIMIT 1")[0][0]}


def scenarios(f, include_new=True):
    now = utcnow()
    d7 = quote((now - timedelta(days=7)).strftime("%Y-%m-%d"))
    d30 = quote((now - timedelta(days=30)).strftime("%Y-%m-%d"))
    deep = max(1, f["total"] // 20 - 5)
    name = quote(f["customer_name"])
    s = [
        ("list: default (page 1, newest first)", "manager", "/api/requests"),
        (f"list: deep page ({deep}, offset {(deep - 1) * 20})", "manager", f"/api/requests?page={deep}"),
        ("list: per_page=100", "manager", "/api/requests?per_page=100"),
        ("filter: priority+status, sort due_at asc", "manager",
         "/api/requests?priority=Critical,High&status=New,Assigned,In%20Progress&sort_by=due_at&order=asc"),
        ("filter: overdue=true", "manager", "/api/requests?overdue=true"),
        ("filter: unresolved for one assignee", "manager", f"/api/requests?assigned_employee_id={f['busy_agent']}&unresolved=true"),
        ("filter: one customer", "manager", f"/api/requests?customer_id={f['heavy_customer']}"),
        ("filter: category + priority", "manager", "/api/requests?category=Payment%20and%20Billing&priority=High"),
        ("search: common word (invoice)", "manager", "/api/requests?q=invoice"),
        ("search: rare word (chargeback)", "manager", "/api/requests?q=chargeback"),
        ("search: customer name", "manager", f"/api/requests?q={name}"),
        ("search: ticket id (#1234)", "manager", "/api/requests?q=%231234"),
        ("sort: priority desc", "manager", "/api/requests?sort_by=priority&order=desc"),
        ("sort: updated_at desc", "manager", "/api/requests?sort_by=updated_at&order=desc"),
        ("combined: priority+category+overdue, sort due_at", "manager",
         "/api/requests?priority=High,Critical&category=Security&overdue=true&sort_by=due_at&order=asc"),
        ("agent scope: list (assigned or unassigned)", f"agent:{f['busy_agent']}", "/api/requests"),
        ("agent scope: unresolved sorted by priority", f"agent:{f['busy_agent']}", "/api/requests?unresolved=true&sort_by=priority&order=desc"),
        ("dashboard: stats", "manager", "/api/dashboard/stats"),
        ("dashboard: attention list", "manager", "/api/dashboard/attention"),
        ("dashboard: overdue list", "manager", "/api/dashboard/overdue"),
        ("dashboard: recent requests", "manager", "/api/dashboard/recent-requests"),
        ("dashboard: workload", "manager", "/api/dashboard/workload"),
        ("dashboard: category distribution", "manager", "/api/dashboard/category-distribution"),
        ("customers: list page 1 (with counts)", "manager", "/api/customers"),
        ("customers: detail (heaviest customer)", "manager", f"/api/customers/{f['heavy_customer']}"),
        ("customers: ticket history page 1", "manager", f"/api/customers/{f['heavy_customer']}/requests"),
        ("ticket: detail", "manager", "/api/requests/5000"),
        ("ticket: history", "manager", "/api/requests/5000/history"),
    ]
    if include_new:
        s += [
            ("filter: created in last 7 days", "manager", f"/api/requests?created_from={d7}"),
            ("filter: created 30d + priority + status", "manager",
             f"/api/requests?created_from={d30}&priority=High&status=New,In%20Progress"),
            ("search: customer id (numeric)", "manager", f"/api/requests?q={f['heavy_customer']}"),
            ("sort: status asc", "manager", "/api/requests?sort_by=status&order=asc"),
        ]
    return s


def token_for(app, who, f):
    eid = {"manager": f["manager"], "admin": f["admin"]}.get(who) or int(who.split(":")[1])
    with app.app_context():
        return create_token(db.session.get(Employee, eid))[0]


def run_scenarios(app, f, n=30, warmup=3, include_new=True):
    client = app.test_client()
    tokens = {}
    out = []
    for name, who, url in scenarios(f, include_new):
        tokens.setdefault(who, token_for(app, who, f))
        h = {"Authorization": f"Bearer {tokens[who]}"}
        for _ in range(warmup):
            client.get(url, headers=h)
        times, queries, status, total = [], [], None, None
        for _ in range(n):
            with app.app_context(), QueryCounter() as qc:
                t0 = time.perf_counter()
                r = client.get(url, headers=h)
                times.append((time.perf_counter() - t0) * 1000)
                queries.append(qc.n)
            status = r.status_code
            body = r.get_json(silent=True) or {}
            total = body.get("total")
        times.sort()
        out.append({"name": name, "url": url, "status": status, "total": total,
                    "p50_ms": round(statistics.median(times), 1),
                    "p95_ms": round(times[max(0, int(len(times) * 0.95) - 1)], 1),
                    "max_ms": round(times[-1], 1), "sql_statements": round(statistics.mean(queries), 1)})
    return out


def explain(sql: str):
    rows = db.session.execute(text("EXPLAIN " + sql)).mappings().all()
    return [{k: (str(v) if v is not None else None) for k, v in r.items()} for r in rows]


def compile_query(query):
    return str(query.statement.compile(dialect=db.engine.dialect, compile_kwargs={"literal_binds": True}))
