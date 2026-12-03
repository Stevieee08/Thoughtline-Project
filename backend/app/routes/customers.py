from flask import Blueprint, g, jsonify, request
from sqlalchemy import case, func

from ..constants import OPEN_STATUSES
from ..errors import AppError
from ..extensions import db
from ..models import Customer, SupportRequest
from ..models.base import iso
from ..services.request_service import _like, scope
from ..utils.pagination import get_page_args, paginate
from ..utils.rbac import login_required

bp = Blueprint("customers", __name__)


def _counts(user, ids):
    """total/open/resolved/latest per customer for the given ids, within the caller's visibility."""
    if not ids:
        return {}
    openc = case((SupportRequest.status.in_(OPEN_STATUSES), 1), else_=0)
    rows = (scope(db.session.query(
        SupportRequest.customer_id, func.count(SupportRequest.id), func.sum(openc),
        func.max(SupportRequest.created_at)), user)
        .filter(SupportRequest.customer_id.in_(ids)).group_by(SupportRequest.customer_id).all())
    return {cid: {"total_requests": t, "open_requests": int(o or 0),
                  "resolved_requests": t - int(o or 0), "latest_complaint_at": iso(latest)}
            for cid, t, o, latest in rows}


def _with_counts(c, counts):
    d = c.to_dict()
    d.update(counts.get(c.id, {"total_requests": 0, "open_requests": 0, "resolved_requests": 0,
                               "latest_complaint_at": None}))
    return d


@bp.get("")
@login_required
def list_customers():
    q = db.session.query(Customer)
    if v := request.args.get("q", "").strip():
        conds = [Customer.name.like(_like(v)), Customer.email.like(_like(v))]
        if v.lstrip("#").isdigit():
            conds.append(Customer.id == int(v.lstrip("#")))
        q = q.filter(db.or_(*conds))
    page, per_page = get_page_args()
    total = q.count()
    rows = q.order_by(Customer.id).limit(per_page).offset((page - 1) * per_page).all()
    counts = _counts(g.user, [c.id for c in rows])
    return jsonify({"items": [_with_counts(c, counts) for c in rows], "page": page, "per_page": per_page,
                    "total": total, "pages": max(1, -(-total // per_page))})


@bp.get("/<int:cid>")
@login_required
def get_customer(cid):
    c = db.session.get(Customer, cid)
    if not c:
        raise AppError("Customer not found", 404, "not_found")
    base = scope(db.session.query(SupportRequest), g.user).filter(SupportRequest.customer_id == cid)
    open_q = base.filter(SupportRequest.status.in_(OPEN_STATUSES))
    resolved = base.filter(SupportRequest.status.in_(["Resolved", "Closed"])).order_by(
        SupportRequest.resolved_at.desc()).limit(5).all()
    cats = (base.with_entities(SupportRequest.category, func.count(SupportRequest.id))
            .group_by(SupportRequest.category).having(func.count(SupportRequest.id) >= 2).all())
    out = _with_counts(c, _counts(g.user, [cid]))
    out["open_complaints"] = [r.to_dict() for r in open_q.order_by(SupportRequest.due_at.asc()).limit(50)]
    out["recently_resolved"] = [r.to_dict() for r in resolved]
    out["repeated_categories"] = sorted(({"category": k, "count": n} for k, n in cats),
                                        key=lambda x: -x["count"])
    return jsonify(out)


@bp.get("/<int:cid>/requests")
@login_required
def customer_requests(cid):
    if not db.session.get(Customer, cid):
        raise AppError("Customer not found", 404, "not_found")
    q = (scope(db.session.query(SupportRequest), g.user).filter(SupportRequest.customer_id == cid)
         .order_by(SupportRequest.created_at.desc()))
    return jsonify(paginate(q, lambda r: r.to_dict()))
