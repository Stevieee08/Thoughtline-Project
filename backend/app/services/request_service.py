import json

from sqlalchemy import case, func, or_

from ..ai import prioritiser
from ..constants import CLOSED_STATUSES, OPEN_STATUSES, PRIORITY_RANK
from ..errors import AppError
from ..extensions import db
from ..models import AIAnalysis, Customer, Employee, RequestHistory, SupportRequest
from ..models.base import utcnow
from . import sla_risk, sla_service
from .audit_service import audit

SORTABLE = {
    "created_at": SupportRequest.created_at,
    "updated_at": SupportRequest.updated_at,
    "due_at": SupportRequest.due_at,
    "id": SupportRequest.id,
    "priority": case(*[(SupportRequest.priority == p, r) for p, r in PRIORITY_RANK.items()], else_=0),
}


def is_privileged(user):
    return user.role in ("manager", "admin")


def scope(query, user):
    """Agents see tickets assigned to them or still unassigned; managers/admins see everything."""
    if is_privileged(user):
        return query
    return query.filter(or_(SupportRequest.assigned_employee_id == user.id,
                            SupportRequest.assigned_employee_id.is_(None)))


def can_modify(user, req):
    return is_privileged(user) or req.assigned_employee_id == user.id


def get_visible_or_404(request_id, user):
    req = scope(db.session.query(SupportRequest), user).filter(SupportRequest.id == request_id).first()
    if not req:  # same response for "missing" and "not permitted": no existence leak
        raise AppError("Support request not found", 404, "not_found")
    return req


def _like(s):
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def filtered_query(user, args):
    q = scope(db.session.query(SupportRequest).join(Customer), user)
    if v := args.get("q", "").strip():
        conds = [SupportRequest.subject.like(_like(v)), Customer.name.like(_like(v)),
                 SupportRequest.description.like(_like(v))]
        if v.lstrip("#").isdigit():
            conds.append(SupportRequest.id == int(v.lstrip("#")))
        q = q.filter(or_(*conds))
    for field in ("priority", "status", "category"):
        if v := args.get(field):
            q = q.filter(getattr(SupportRequest, field).in_(v.split(",")))
    if v := args.get("assigned_employee_id"):
        if v == "unassigned":
            q = q.filter(SupportRequest.assigned_employee_id.is_(None))
        elif v.isdigit():
            q = q.filter(SupportRequest.assigned_employee_id == int(v))
        else:
            raise AppError("assigned_employee_id must be an id or 'unassigned'", 400)
    if v := args.get("customer_id"):
        if not v.isdigit():
            raise AppError("customer_id must be an integer", 400)
        q = q.filter(SupportRequest.customer_id == int(v))
    if args.get("overdue") == "true":
        q = q.filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.due_at < utcnow())
    if args.get("unresolved") == "true":
        q = q.filter(SupportRequest.status.in_(OPEN_STATUSES))
    if args.get("escalated") == "true":
        q = q.filter(SupportRequest.escalated.is_(True))
    sort = args.get("sort_by", "created_at")
    if sort not in SORTABLE:
        raise AppError(f"sort_by must be one of {sorted(SORTABLE)}", 400)
    col = SORTABLE[sort]
    desc = args.get("order", "desc") != "asc"
    return q.order_by(col.desc() if desc else col.asc(), SupportRequest.id.desc())


def _history(req, user, **kw):
    req.updated_at = utcnow()
    h = RequestHistory(request_id=req.id, updated_by=user.id if user else None, **kw)
    db.session.add(h)
    return h


def _resolve_customer(data):
    if data.customer_id is not None:
        c = db.session.get(Customer, data.customer_id)
        if not c:
            raise AppError("Customer not found", 404, "not_found")
        return c
    if data.new_customer:
        nc = data.new_customer
        c = db.session.query(Customer).filter_by(email=nc.email).first()
        if c:
            return c
        c = Customer(name=nc.name, email=nc.email, phone=nc.phone)
        db.session.add(c)
        db.session.flush()
        return c
    raise AppError("customer_id or new_customer is required", 422, "validation_error")


def create_request(user, data):
    customer = _resolve_customer(data)
    analysis = prioritiser.analyse(data.subject, data.description)
    rec = analysis.result
    priority = data.priority or rec.recommended_priority
    now = utcnow()
    req = SupportRequest(customer_id=customer.id, subject=data.subject, description=data.description,
                         category=data.category or rec.category, priority=priority, status="New",
                         created_at=now, updated_at=now, embedding_status="pending")
    sla_service.apply_deadlines(req)
    db.session.add(req)
    db.session.flush()
    db.session.add(AIAnalysis(
        request_id=req.id, model_name=analysis.model_name, model_version=analysis.model_version,
        source=analysis.source, recommended_category=rec.category,
        recommended_priority=rec.recommended_priority, severity=rec.severity,
        business_impact=rec.business_impact, time_sensitivity=rec.time_sensitivity,
        reasoning=rec.reasoning, suggested_action=rec.suggested_action,
        rules_triggered=json.dumps(analysis.rules_triggered)))
    overridden = data.priority and data.priority != rec.recommended_priority
    _history(req, user, event_type="created", new_status="New", new_priority=priority,
             comment="Ticket created", override_reason=data.override_reason if overridden else None)
    audit("request.create", "support_request", req.id,
          {"priority": priority, "ai_recommended": rec.recommended_priority, "ai_source": analysis.source})
    _risk(req, "create")
    db.session.commit()
    _schedule_similarity(req.id)  # embeddings + duplicate detection never block or fail ticket creation
    db.session.refresh(req)
    return req, analysis


def update_fields(user, req, data):
    if not can_modify(user, req):
        raise AppError("You can only edit tickets assigned to you", 403, "forbidden")
    changes = data.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(req, k, v)
    _history(req, user, event_type="update", comment="Updated fields: " + ", ".join(sorted(changes)) if changes else "No changes")
    audit("request.update", "support_request", req.id, changes)
    _risk(req, "update")
    db.session.commit()
    if {"subject", "description"} & set(changes):
        _schedule_similarity(req.id)  # text changed: re-embed and re-detect
    return req


def change_status(user, req, new_status, comment=None):
    if not can_modify(user, req):
        raise AppError("You can only update tickets assigned to you", 403, "forbidden")
    if new_status == "Assigned" and not req.assigned_employee_id:
        raise AppError("Assign the ticket to an employee before setting status to Assigned", 422, "validation_error")
    prev = req.status
    if prev == new_status:
        return req
    req.status = new_status
    if new_status in CLOSED_STATUSES:
        req.resolved_at = req.resolved_at or utcnow()
    else:
        req.resolved_at = None
    if new_status in sla_service.RESPONSE_STATUSES:
        sla_service.mark_first_response(req)
    _history(req, user, event_type="status_change", previous_status=prev, new_status=new_status, comment=comment)
    audit("request.status", "support_request", req.id, {"from": prev, "to": new_status})
    _risk(req, "status")
    db.session.commit()
    return req


def change_priority(user, req, new_priority, reason=None):
    if not is_privileged(user):
        raise AppError("Only managers and admins can change priority", 403, "forbidden")
    prev = req.priority
    if prev == new_priority:
        return req
    req.priority = new_priority
    sla_service.apply_deadlines(req)
    ai = req.latest_analysis()
    overriding = ai is not None and new_priority != ai.recommended_priority
    _history(req, user, event_type="priority_change", previous_priority=prev, new_priority=new_priority,
             override_reason=reason if overriding else None, comment=reason if not overriding else None)
    audit("request.priority", "support_request", req.id,
          {"from": prev, "to": new_priority, "ai_recommended": ai.recommended_priority if ai else None,
           "override_reason": reason})
    _risk(req, "priority")
    db.session.commit()
    return req


def assign(user, req, employee_id):
    prev = req.assigned_employee_id
    if is_privileged(user) or employee_id == user.id and prev is None:
        pass
    else:
        raise AppError("Agents can only assign unassigned tickets to themselves", 403, "forbidden")
    if employee_id is not None:
        emp = db.session.get(Employee, employee_id)
        if not emp or not emp.is_active:
            raise AppError("Employee not found or inactive", 404, "not_found")
    if prev == employee_id:
        return req
    req.assigned_employee_id = employee_id
    prev_status = req.status
    if employee_id and req.status == "New":
        req.status = "Assigned"
    elif employee_id is None and req.status == "Assigned":
        req.status = "New"
    _history(req, user, event_type="assignment", previous_assignee_id=prev, new_assignee_id=employee_id,
             previous_status=prev_status, new_status=req.status)
    audit("request.assign", "support_request", req.id, {"from": prev, "to": employee_id})
    _risk(req, "assign")
    db.session.commit()
    return req


def add_comment(user, req, text):
    h = _history(req, user, event_type="comment", comment=text)
    sla_service.mark_first_response(req)  # an internal note by staff counts as the first response
    audit("request.comment", "support_request", req.id)
    _risk(req, "comment")
    db.session.commit()
    return h


def escalate(user, req, reason=None):
    if not is_privileged(user):
        raise AppError("Only managers and admins can escalate", 403, "forbidden")
    prev = req.priority
    req.escalated = True
    if PRIORITY_RANK[prev] < PRIORITY_RANK["Critical"]:
        req.priority = "Critical"
        sla_service.apply_deadlines(req)
    _history(req, user, event_type="escalation", previous_priority=prev, new_priority=req.priority,
             comment=reason or "Escalated by manager")
    audit("request.escalate", "support_request", req.id, {"reason": reason})
    _risk(req, "escalate")
    db.session.commit()
    return req


def _risk(req, trigger):
    """Recalculate SLA risk whenever information that feeds the score changes (staged; caller commits)."""
    sla_risk.refresh(req, trigger)


def _schedule_similarity(req_id):
    from . import jobs, similarity_service  # local import: similarity_service imports this module

    jobs.submit(similarity_service.process_ticket, req_id)


def count_by(user, column):
    q = scope(db.session.query(column, func.count(SupportRequest.id)), user)
    return dict(q.group_by(column).all())
