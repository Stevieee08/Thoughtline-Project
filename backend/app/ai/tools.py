"""Allowlisted, permission-checked tools the chat model may call.

The model never touches SQL: it can only name a tool here and supply arguments, which are
validated by Pydantic (extra args forbidden) before a fixed SQLAlchemy query runs under the
calling employee's visibility scope. Results are capped and contain no emails, phones or secrets.
"""
import logging
from collections.abc import Callable
from typing import Literal

from flask import current_app
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func

from ..constants import OPEN_STATUSES
from ..extensions import db
from ..models import Customer, SupportRequest
from ..models.base import iso, utcnow
from ..schemas.requests import Category, Status
from ..services import dashboard_service
from ..services.request_service import scope

log = logging.getLogger("support.ai")


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoArgs(_Args):
    pass


class LimitArgs(_Args):
    limit: int = Field(default=10, ge=1, le=25)


class CustomerOptArgs(_Args):
    customer_id: int | None = Field(default=None, ge=1)
    limit: int = Field(default=15, ge=1, le=25)


class CategoryArgs(_Args):
    category: Category
    unresolved_only: bool = True
    limit: int = Field(default=15, ge=1, le=25)


class TicketArgs(_Args):
    ticket_id: int = Field(ge=1)


class CustomerArgs(_Args):
    customer_id: int = Field(ge=1)


class StatusArgs(_Args):
    status: Status
    limit: int = Field(default=15, ge=1, le=25)


def compact(r: SupportRequest) -> dict:
    return {
        "id": r.id, "customer_id": r.customer_id, "customer_name": r.customer.name,
        "subject": r.subject, "category": r.category, "priority": r.priority, "status": r.status,
        "assigned_to": r.assignee.name if r.assignee else None, "escalated": r.escalated,
        "created_at": iso(r.created_at), "due_at": iso(r.due_at), "is_overdue": r.due_at is not None
        and r.status in OPEN_STATUSES and r.due_at < utcnow(),
        "sla_risk_level": r.sla_risk_level, "sla_risk_score": r.sla_risk_score,
    }


def _listing(query, limit):
    cap = min(limit, current_app.config["MAX_CHAT_ROWS"])
    total = query.count()
    rows = query.limit(cap).all()
    return {"total_matching": total, "returned": len(rows), "truncated": total > len(rows),
            "tickets": [compact(r) for r in rows]}


def _base(user):
    return scope(db.session.query(SupportRequest), user)


def get_urgent_requests(user, a: LimitArgs):
    q = (_base(user).filter(SupportRequest.priority.in_(["Critical", "High"]), SupportRequest.status.in_(OPEN_STATUSES))
         .order_by(func.field(SupportRequest.priority, "Critical", "High"), SupportRequest.due_at.asc()))
    return _listing(q, a.limit)


def get_unresolved_requests(user, a: CustomerOptArgs):
    q = _base(user).filter(SupportRequest.status.in_(OPEN_STATUSES))
    if a.customer_id:
        if not db.session.get(Customer, a.customer_id):
            return {"error": f"Customer {a.customer_id} does not exist"}
        q = q.filter(SupportRequest.customer_id == a.customer_id)
    return _listing(q.order_by(SupportRequest.due_at.asc()), a.limit)


def get_overdue_requests(user, a: LimitArgs):
    q = (_base(user).filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.due_at < utcnow())
         .order_by(SupportRequest.due_at.asc()))
    return _listing(q, a.limit)


def get_requests_by_category(user, a: CategoryArgs):
    q = _base(user).filter(SupportRequest.category == a.category)
    if a.unresolved_only:
        q = q.filter(SupportRequest.status.in_(OPEN_STATUSES))
    return _listing(q.order_by(SupportRequest.created_at.desc()), a.limit)


def get_requests_by_status(user, a: StatusArgs):
    q = _base(user).filter(SupportRequest.status == a.status).order_by(SupportRequest.created_at.desc())
    return _listing(q, a.limit)


def get_ticket_details(user, a: TicketArgs):
    r = _base(user).filter(SupportRequest.id == a.ticket_id).first()
    if not r:  # also covers tickets the caller is not permitted to see
        return {"error": f"Ticket {a.ticket_id} was not found or you do not have access to it"}
    out = compact(r)
    out["description"] = r.description[:1500]
    ai = r.latest_analysis()
    out["ai_recommended_priority"] = ai.recommended_priority if ai else None
    out["ai_reasoning"] = ai.reasoning if ai else None
    out["history"] = [{"event": h.event_type, "by": h.author.name if h.author else "System",
                       "from_status": h.previous_status, "to_status": h.new_status,
                       "comment": (h.comment or "")[:300], "at": iso(h.created_at)} for h in r.history[-10:]]
    return {"ticket": out}


def get_customer_history(user, a: CustomerArgs):
    c = db.session.get(Customer, a.customer_id)
    if not c:
        return {"error": f"Customer {a.customer_id} does not exist"}
    q = _base(user).filter(SupportRequest.customer_id == c.id).order_by(SupportRequest.created_at.desc())
    res = _listing(q, 25)
    res["customer"] = {"customer_id": c.id, "customer_name": c.name}
    res["unresolved_count"] = sum(1 for t in res["tickets"] if t["status"] in OPEN_STATUSES)
    return res


class RiskArgs(_Args):
    level: Literal["High", "Medium", "Low"] = "High"
    limit: int = Field(default=10, ge=1, le=25)


def get_sla_risk_requests(user, a: RiskArgs):
    """Uses the stored rule-based SLA risk assessment (not an ML prediction)."""
    q = (_base(user).filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.sla_risk_level == a.level)
         .order_by(SupportRequest.sla_risk_score.desc(), SupportRequest.due_at.asc(), SupportRequest.id.asc()))
    out = _listing(q, a.limit)
    out["risk_method"] = "rule-based scoring"
    return out


def get_dashboard_statistics(user, a: NoArgs):
    return {"statistics": dashboard_service.stats(user),
            "by_category": {d["name"]: d["count"] for d in dashboard_service.category_distribution(user)}}


def get_customers_with_most_unresolved(user, a: LimitArgs):
    rows = (scope(db.session.query(Customer.id, Customer.name, func.count(SupportRequest.id).label("n"))
                  .join(SupportRequest, SupportRequest.customer_id == Customer.id), user)
            .filter(SupportRequest.status.in_(OPEN_STATUSES))
            .group_by(Customer.id).order_by(func.count(SupportRequest.id).desc(), Customer.id).limit(min(a.limit, 25)).all())
    return {"customers": [{"customer_id": i, "customer_name": n, "unresolved": c} for i, n, c in rows]}


class Tool:
    def __init__(self, fn: Callable, args_model: type[_Args], description: str):
        self.fn, self.args_model, self.description = fn, args_model, description


TOOLS: dict[str, Tool] = {
    "get_urgent_requests": Tool(get_urgent_requests, LimitArgs,
        "List open Critical and High priority tickets, most urgent first."),
    "get_unresolved_requests": Tool(get_unresolved_requests, CustomerOptArgs,
        "List unresolved (not Resolved/Closed) tickets, optionally for one customer_id."),
    "get_overdue_requests": Tool(get_overdue_requests, LimitArgs,
        "List open tickets that have passed their SLA due date."),
    "get_requests_by_category": Tool(get_requests_by_category, CategoryArgs,
        "List tickets in a category (e.g. 'Payment and Billing'); unresolved_only defaults to true."),
    "get_requests_by_status": Tool(get_requests_by_status, StatusArgs,
        "List tickets with a given status."),
    "get_ticket_details": Tool(get_ticket_details, TicketArgs,
        "Full details and recent history of one ticket by ticket_id."),
    "get_customer_history": Tool(get_customer_history, CustomerArgs,
        "Complete ticket history of one customer by customer_id."),
    "get_dashboard_statistics": Tool(get_dashboard_statistics, NoArgs,
        "Aggregate workload statistics: totals, critical, overdue, unresolved, per-category counts."),
    "get_sla_risk_requests": Tool(get_sla_risk_requests, RiskArgs,
        "List open tickets at a given SLA risk level (High/Medium/Low) from the rule-based risk monitor."),
    "get_customers_with_most_unresolved": Tool(get_customers_with_most_unresolved, LimitArgs,
        "Rank customers by number of unresolved tickets."),
}


def tool_specs() -> list[dict]:
    return [{"name": n, "description": t.description, "parameters": t.args_model.model_json_schema()}
            for n, t in TOOLS.items()]


def execute_tool(user, name: str, args: dict) -> dict:
    """The single entry point the model can reach. Never raises; returns {'error': ...} instead."""
    tool = TOOLS.get(name)
    if tool is None:
        return {"error": f"Unknown tool '{name}'"}
    try:
        parsed = tool.args_model.model_validate(args or {})
    except ValidationError as e:
        msgs = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors(include_url=False))
        return {"error": f"Invalid arguments: {msgs}"}
    try:
        result = tool.fn(user, parsed)
        db.session.rollback()  # tools are read-only; ensure no transaction lingers
        return result
    except Exception:
        log.exception("Tool %s failed", name)
        db.session.rollback()
        return {"error": "The tool failed to run"}
