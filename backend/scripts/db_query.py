"""Tiny read-only helper for the e2e test: prints JSON for a named query against the app database."""
import json
import sys

from sqlalchemy import text

from app import create_app
from app.extensions import db

OPEN = "('New','Assigned','In Progress','Waiting for Customer')"
QUERIES = {
    "ticket_by_subject": ("SELECT id, status, priority, category, assigned_employee_id FROM support_requests WHERE subject = :a", 1),
    "critical_open_ids": (f"SELECT id FROM support_requests WHERE priority='Critical' AND status IN {OPEN}", 0),
    "ai_for_ticket": ("SELECT recommended_priority, recommended_category, source FROM ai_analysis WHERE request_id = :a", 1),
    "history_types": ("SELECT event_type FROM request_history WHERE request_id = :a ORDER BY id", 1),
    "total_count": ("SELECT COUNT(*) FROM support_requests", 0),
    "unresolved_count": (f"SELECT COUNT(*) FROM support_requests WHERE status IN {OPEN}", 0),
}

name, args = sys.argv[1], sys.argv[2:]
sql, n = QUERIES[name]
with create_app().app_context():
    rows = db.session.execute(text(sql), {"a": args[0]} if n else {}).all()
    print(json.dumps([list(r) for r in rows]))
