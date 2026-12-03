from datetime import timedelta

from ..constants import OPEN_STATUSES
from ..extensions import db
from ..models import SLARule
from ..models.base import utcnow

DEFAULT_SLA_HOURS = {"Critical": 4, "High": 8, "Medium": 24, "Low": 72}
DEFAULT_WARN_HOURS = {"Critical": 1, "High": 2, "Medium": 4, "Low": 12}
DEFAULT_RESPONSE_HOURS = {"Critical": 1, "High": 2, "Medium": 8, "Low": 24}
# statuses that count as a "first response" when an employee moves a ticket into them
RESPONSE_STATUSES = ("In Progress", "Waiting for Customer", "Resolved", "Closed")


def resolve_hours(priority: str) -> int:
    rule = db.session.query(SLARule).filter_by(priority=priority).first()
    return rule.resolve_hours if rule else DEFAULT_SLA_HOURS.get(priority, 24)


def response_hours(priority: str) -> int:
    rule = db.session.query(SLARule).filter_by(priority=priority).first()
    return rule.response_hours if rule else DEFAULT_RESPONSE_HOURS.get(priority, 8)


def compute_due_at(created_at, priority):
    return created_at + timedelta(hours=resolve_hours(priority))


def compute_response_due_at(created_at, priority):
    return created_at + timedelta(hours=response_hours(priority))


def apply_deadlines(req):
    """(Re)derive both SLA deadlines from creation time and the current priority's rule."""
    req.due_at = compute_due_at(req.created_at, req.priority)
    req.response_due_at = compute_response_due_at(req.created_at, req.priority)


def mark_first_response(req, when=None):
    if req.first_response_at is None:
        req.first_response_at = when or utcnow()


def is_overdue(req) -> bool:
    return bool(req.due_at and req.status in OPEN_STATUSES and req.due_at < utcnow())


def seed_default_rules():
    for p, h in DEFAULT_SLA_HOURS.items():
        if not db.session.query(SLARule).filter_by(priority=p).first():
            db.session.add(SLARule(priority=p, resolve_hours=h, warn_hours=DEFAULT_WARN_HOURS[p],
                                   response_hours=DEFAULT_RESPONSE_HOURS[p]))
    db.session.commit()
