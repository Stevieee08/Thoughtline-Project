from flask import Blueprint, g, jsonify, request

from ..extensions import db
from ..schemas.requests import (
    AssignIn,
    CommentIn,
    CreateRequestIn,
    EscalateIn,
    PriorityIn,
    StatusIn,
    UpdateRequestIn,
)
from ..services import request_service as rs
from ..utils.pagination import paginate
from ..utils.rbac import login_required

bp = Blueprint("requests", __name__)


def _body():
    return request.get_json(silent=True) or {}


@bp.get("")
@login_required
def list_requests():
    q = rs.filtered_query(g.user, request.args)
    return jsonify(paginate(q, lambda r: r.to_dict()))


@bp.post("")
@login_required
def create():
    data = CreateRequestIn.model_validate(_body())
    req, analysis = rs.create_request(g.user, data)
    out = req.to_dict(detail=True)
    out["ai_status"] = analysis.source
    out["ai_error"] = analysis.ai_error
    return jsonify(out), 201


@bp.get("/<int:rid>")
@login_required
def get(rid):
    return jsonify(rs.get_visible_or_404(rid, g.user).to_dict(detail=True))


@bp.put("/<int:rid>")
@login_required
def update(rid):
    req = rs.get_visible_or_404(rid, g.user)
    rs.update_fields(g.user, req, UpdateRequestIn.model_validate(_body()))
    return jsonify(req.to_dict(detail=True))


@bp.patch("/<int:rid>/status")
@login_required
def status(rid):
    data = StatusIn.model_validate(_body())
    req = rs.get_visible_or_404(rid, g.user)
    rs.change_status(g.user, req, data.status, data.comment)
    return jsonify(req.to_dict(detail=True))


@bp.patch("/<int:rid>/priority")
@login_required
def priority(rid):
    data = PriorityIn.model_validate(_body())
    req = rs.get_visible_or_404(rid, g.user)
    rs.change_priority(g.user, req, data.priority, data.reason)
    return jsonify(req.to_dict(detail=True))


@bp.patch("/<int:rid>/assign")
@login_required
def assign(rid):
    data = AssignIn.model_validate(_body())
    req = rs.get_visible_or_404(rid, g.user)
    rs.assign(g.user, req, data.employee_id)
    return jsonify(req.to_dict(detail=True))


@bp.post("/<int:rid>/escalate")
@login_required
def escalate(rid):
    data = EscalateIn.model_validate(_body())
    req = rs.get_visible_or_404(rid, g.user)
    rs.escalate(g.user, req, data.reason)
    return jsonify(req.to_dict(detail=True))


@bp.get("/<int:rid>/history")
@login_required
def history(rid):
    req = rs.get_visible_or_404(rid, g.user)
    return jsonify({"items": [h.to_dict() for h in reversed(req.history)]})


@bp.post("/<int:rid>/comments")
@login_required
def comment(rid):
    data = CommentIn.model_validate(_body())
    req = rs.get_visible_or_404(rid, g.user)
    h = rs.add_comment(g.user, req, data.comment)
    db.session.refresh(h)
    return jsonify(h.to_dict()), 201
