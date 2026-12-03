from datetime import timedelta

from flask import Blueprint, g, jsonify, request
from sqlalchemy import and_, func, or_

from ..constants import OPEN_STATUSES
from ..errors import AppError
from ..extensions import db
from ..models import SLARiskPrediction, SupportRequest
from ..models.base import iso, utcnow
from ..services import sla_risk
from ..services.audit_service import audit
from ..services.request_service import get_visible_or_404, scope
from ..utils.pagination import paginate
from ..utils.rbac import login_required, require_roles

bp = Blueprint("sla", __name__)
LEVELS = ("High", "Medium", "Low")


def _top_factors(req, n=3):
    latest = (db.session.query(SLARiskPrediction).filter_by(request_id=req.id)
              .order_by(SLARiskPrediction.id.desc()).first())
    if not latest:
        return []
    return [f for f in latest.to_dict()["factors"] if f["points"] > 0][:n]


def _risk_row(req):
    d = req.to_dict()
    d["risk_factors"] = _top_factors(req)
    return d


@bp.get("/sla/summary")
@login_required
def summary():
    """Dashboard 'SLA Risk Monitor': counts per level + highest-risk tickets (caller's scope)."""
    sla_risk.maybe_sweep_async()
    counts = dict(scope(db.session.query(SupportRequest.sla_risk_level, func.count(SupportRequest.id)), g.user)
                  .filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.sla_risk_level.isnot(None))
                  .group_by(SupportRequest.sla_risk_level).all())
    top = (scope(db.session.query(SupportRequest), g.user)
           .filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.sla_risk_level == "High")
           .order_by(SupportRequest.sla_risk_score.desc(), SupportRequest.due_at.asc(), SupportRequest.id.asc())
           .limit(8).all())
    return jsonify({"counts": {lv: counts.get(lv, 0) for lv in LEVELS}, "high_risk": [_risk_row(r) for r in top],
                    "model": {"name": "rules", "description": "Rule-based scoring (not machine learning)"}})


@bp.get("/sla/risk")
@login_required
def risk_list():
    levels = [x for x in request.args.get("level", "High,Medium").split(",") if x]
    if any(lv not in LEVELS for lv in levels):
        raise AppError("level must be High, Medium or Low", 400)
    q = (scope(db.session.query(SupportRequest), g.user)
         .filter(SupportRequest.status.in_(OPEN_STATUSES), SupportRequest.sla_risk_level.in_(levels))
         .order_by(SupportRequest.sla_risk_score.desc(), SupportRequest.due_at.asc(), SupportRequest.id.asc()))
    return jsonify(paginate(q, _risk_row))


@bp.get("/sla/approaching")
@require_roles("manager", "admin")
def approaching():
    """Manager view: open tickets whose response or resolution deadline falls within the next N hours."""
    try:
        hours = float(request.args.get("hours", 8))
    except ValueError:
        raise AppError("hours must be a number", 400)
    if not 0 < hours <= 24 * 14:
        raise AppError("hours must be between 0 and 336", 400)
    kind = request.args.get("kind", "any")
    if kind not in ("any", "response", "resolution"):
        raise AppError("kind must be any, response or resolution", 400)
    now = utcnow()
    end = now + timedelta(hours=hours)
    resolution = and_(SupportRequest.due_at >= now, SupportRequest.due_at <= end)
    response = and_(SupportRequest.first_response_at.is_(None), SupportRequest.response_due_at >= now,
                    SupportRequest.response_due_at <= end)
    cond = {"any": or_(resolution, response), "response": response, "resolution": resolution}[kind]
    next_deadline = func.least(func.coalesce(func.if_(SupportRequest.first_response_at.is_(None),
                                                      SupportRequest.response_due_at, None), SupportRequest.due_at),
                               SupportRequest.due_at)
    order = SupportRequest.response_due_at if kind == "response" else SupportRequest.due_at if kind == "resolution" else next_deadline
    q = (db.session.query(SupportRequest).filter(SupportRequest.status.in_(OPEN_STATUSES), cond)
         .order_by(order.asc(), SupportRequest.id.asc()))

    def row(r):
        d = _risk_row(r)
        d["response_pending"] = r.first_response_at is None
        return d

    out = paginate(q, row)
    out["window_hours"], out["kind"], out["generated_at"] = hours, kind, iso(now)
    return jsonify(out)


@bp.get("/requests/<int:rid>/sla")
@login_required
def ticket_sla(rid):
    """Deadlines, live risk assessment with reasons, and prediction history for one ticket."""
    req = get_visible_or_404(rid, g.user)
    result = sla_risk.refresh(req, "view")  # assessing on view keeps the stored value current
    db.session.commit()
    now = utcnow()

    def remaining(dt):
        return round((dt - now).total_seconds() / 3600, 2) if dt else None

    history = (db.session.query(SLARiskPrediction).filter_by(request_id=rid)
               .order_by(SLARiskPrediction.id.desc()).limit(20).all())
    return jsonify({
        "request_id": rid, "status": req.status,
        "response": {"due_at": iso(req.response_due_at), "first_response_at": iso(req.first_response_at),
                     "remaining_hours": None if req.first_response_at else remaining(req.response_due_at),
                     "met": (req.first_response_at <= req.response_due_at) if req.first_response_at and req.response_due_at else None,
                     "breached": bool(req.response_due_at and (req.first_response_at or now) > req.response_due_at)},
        "resolution": {"due_at": iso(req.due_at), "resolved_at": iso(req.resolved_at),
                       "remaining_hours": None if req.resolved_at else remaining(req.due_at),
                       "breached": bool(req.due_at and (req.resolved_at or now) > req.due_at)},
        "risk": None if result is None else {
            "score": result.score, "level": result.level,
            "factors": [f.__dict__ for f in result.factors],
            "model_name": "rules", "model_version": sla_risk.get_model().version,
            "assessed_at": iso(req.sla_risk_updated_at)},
        "history": [h.to_dict() for h in history],
    })


@bp.post("/sla/recalculate")
@require_roles("manager", "admin")
def recalculate():
    result = sla_risk.sweep()
    audit("sla.recalculate", "system", None, result)
    db.session.commit()
    return jsonify(result)
