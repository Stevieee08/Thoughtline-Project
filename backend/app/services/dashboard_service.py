from datetime import timedelta

from sqlalchemy import and_, func, or_

from ..constants import CATEGORIES, OPEN_STATUSES, PRIORITIES, STATUSES
from ..extensions import db
from ..models import Employee, SLARule, SupportRequest
from ..models.base import utcnow
from .request_service import scope
from .sla_service import DEFAULT_WARN_HOURS

LONG_RUNNING_DAYS = 7


def _q(user):
    return scope(db.session.query(SupportRequest), user)


def _count(user, *conds):
    return scope(db.session.query(func.count(SupportRequest.id)), user).filter(*conds).scalar() or 0


def approaching_condition():
    now = utcnow()
    warn = {r.priority: r.warn_hours for r in db.session.query(SLARule).all()} or DEFAULT_WARN_HOURS
    return or_(*[and_(SupportRequest.priority == p,
                      SupportRequest.due_at >= now,
                      SupportRequest.due_at <= now + timedelta(hours=warn.get(p, 2)))
                 for p in PRIORITIES])


def stats(user):
    now = utcnow()
    openc = SupportRequest.status.in_(OPEN_STATUSES)
    return {
        "total": _count(user),
        "new": _count(user, SupportRequest.status == "New"),
        "critical": _count(user, SupportRequest.priority == "Critical", openc),
        "high": _count(user, SupportRequest.priority == "High", openc),
        "in_progress": _count(user, SupportRequest.status == "In Progress"),
        "unresolved": _count(user, openc),
        "overdue": _count(user, openc, SupportRequest.due_at < now),
        "resolved": _count(user, SupportRequest.status.in_(["Resolved", "Closed"])),
        "unassigned": _count(user, openc, SupportRequest.assigned_employee_id.is_(None)),
        "approaching_due": _count(user, openc, approaching_condition()),
        "long_running": _count(user, openc, SupportRequest.created_at < now - timedelta(days=LONG_RUNNING_DAYS)),
    }


def distribution(user, column, order):
    rows = dict(scope(db.session.query(column, func.count(SupportRequest.id)), user).group_by(column).all())
    return [{"name": k, "count": rows.get(k, 0)} for k in order]


def priority_distribution(user):
    return distribution(user, SupportRequest.priority, PRIORITIES)


def status_distribution(user):
    return distribution(user, SupportRequest.status, STATUSES)


def category_distribution(user):
    return distribution(user, SupportRequest.category, CATEGORIES)


def recent_requests(user, limit=8):
    return [r.to_dict() for r in _q(user).order_by(SupportRequest.created_at.desc()).limit(limit)]


def recently_updated(user, limit=8):
    return [r.to_dict() for r in _q(user).order_by(SupportRequest.updated_at.desc()).limit(limit)]


def attention(user, limit=8):
    """Open Critical tickets first, then High, soonest-due first."""
    q = _q(user).filter(SupportRequest.priority.in_(["Critical", "High"]), SupportRequest.status.in_(OPEN_STATUSES))
    prio = func.field(SupportRequest.priority, "Critical", "High")
    return [r.to_dict() for r in q.order_by(prio, SupportRequest.due_at.asc()).limit(limit)]


def overdue(user, limit=8):
    q = _q(user).filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.due_at < utcnow())
    return [r.to_dict() for r in q.order_by(SupportRequest.due_at.asc()).limit(limit)]


def workload():
    """Open tickets per employee (managers/admins only; enforced in the route)."""
    rows = (db.session.query(Employee.id, Employee.name, Employee.role, func.count(SupportRequest.id))
            .outerjoin(SupportRequest, and_(SupportRequest.assigned_employee_id == Employee.id,
                                            SupportRequest.status.in_(OPEN_STATUSES)))
            .filter(Employee.is_active.is_(True)).group_by(Employee.id).order_by(Employee.name).all())
    overdue_rows = dict(db.session.query(SupportRequest.assigned_employee_id, func.count(SupportRequest.id))
                        .filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.due_at < utcnow(),
                                SupportRequest.assigned_employee_id.isnot(None))
                        .group_by(SupportRequest.assigned_employee_id).all())
    return [{"employee_id": i, "name": n, "role": r, "open": c, "overdue": overdue_rows.get(i, 0)}
            for i, n, r, c in rows]
