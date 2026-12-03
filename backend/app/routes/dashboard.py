from flask import Blueprint, g, jsonify

from ..services import dashboard_service as ds
from ..utils.rbac import login_required, require_roles

bp = Blueprint("dashboard", __name__)


@bp.get("/stats")
@login_required
def stats():
    return jsonify(ds.stats(g.user))


@bp.get("/priority-distribution")
@login_required
def priority_distribution():
    return jsonify({"items": ds.priority_distribution(g.user)})


@bp.get("/status-distribution")
@login_required
def status_distribution():
    return jsonify({"items": ds.status_distribution(g.user)})


@bp.get("/category-distribution")
@login_required
def category_distribution():
    return jsonify({"items": ds.category_distribution(g.user)})


@bp.get("/recent-requests")
@login_required
def recent_requests():
    return jsonify({"items": ds.recent_requests(g.user)})


@bp.get("/recently-updated")
@login_required
def recently_updated():
    return jsonify({"items": ds.recently_updated(g.user)})


@bp.get("/attention")
@login_required
def attention():
    return jsonify({"items": ds.attention(g.user)})


@bp.get("/overdue")
@login_required
def overdue():
    return jsonify({"items": ds.overdue(g.user)})


@bp.get("/workload")
@require_roles("manager", "admin")
def workload():
    return jsonify({"items": ds.workload()})
