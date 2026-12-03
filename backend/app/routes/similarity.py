from typing import Literal

from flask import Blueprint, current_app, g, jsonify, request
from pydantic import BaseModel, ConfigDict, Field

from ..errors import AppError
from ..extensions import db
from ..services import similarity_service as ss
from ..services.request_service import get_visible_or_404
from ..utils.pagination import get_page_args
from ..utils.rbac import login_required, require_roles

bp = Blueprint("similarity", __name__)


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    note: str | None = Field(default=None, max_length=1000)
    relation_type: Literal["duplicate", "related"] | None = None


class MergeIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    keep_id: int | None = None
    note: str | None = Field(default=None, max_length=1000)


def _body():
    return request.get_json(silent=True) or {}


@bp.get("/requests/<int:rid>/similar")
@login_required
def similar(rid):
    req = get_visible_or_404(rid, g.user)
    return jsonify(ss.similar_for(req, g.user))


@bp.post("/requests/<int:rid>/similar/rescan")
@login_required
def rescan(rid):
    get_visible_or_404(rid, g.user)
    result = ss.process_ticket(rid)  # synchronous on purpose: the user asked for it explicitly
    req = get_visible_or_404(rid, g.user)
    status = 503 if result["status"] == "failed" else 200
    body = ss.similar_for(req, g.user)
    if result["status"] == "failed":
        body["error"] = {"code": "embedding_unavailable",
                         "message": "Similarity analysis is temporarily unavailable. The ticket itself is unaffected."}
    return jsonify(body), status


@bp.post("/relationships/<int:rel_id>/confirm")
@login_required
def confirm(rel_id):
    data = ReviewIn.model_validate(_body())
    return jsonify(ss.review(rel_id, g.user, "confirm", data.note, data.relation_type))


@bp.post("/relationships/<int:rel_id>/reject")
@login_required
def reject(rel_id):
    data = ReviewIn.model_validate(_body())
    return jsonify(ss.review(rel_id, g.user, "reject", data.note))


@bp.post("/relationships/<int:rel_id>/merge")
@require_roles("manager", "admin")
def merge(rel_id):
    data = MergeIn.model_validate(_body())
    return jsonify(ss.merge(rel_id, g.user, data.keep_id, data.note))


@bp.get("/duplicates")
@login_required
def duplicates():
    kind = request.args.get("type", "duplicate") or None
    status = request.args.get("status", "pending") or None
    if kind not in (None, "duplicate", "related") or status not in (None, "pending", "confirmed", "rejected"):
        raise AppError("invalid type or status filter", 400)
    page, per_page = get_page_args()
    return jsonify(ss.list_relationships(g.user, kind, status, page, per_page))


@bp.get("/issues/groups")
@login_required
def groups():
    open_only = request.args.get("all") != "true"
    return jsonify({"items": ss.list_groups(g.user, limit=50, open_only=open_only)})


@bp.get("/issues/groups/<int:gid>")
@login_required
def group(gid):
    return jsonify(ss.group_detail(g.user, gid))


@bp.post("/issues/groups/<int:gid>/summary")
@require_roles("manager", "admin")
def summarise(gid):
    return jsonify(ss.summarise_group(gid, g.user))


@bp.get("/issues/emerging")
@login_required
def emerging():
    try:
        days = int(request.args.get("days", 7))
    except ValueError:
        raise AppError("days must be an integer", 400)
    if not 1 <= days <= 90:
        raise AppError("days must be between 1 and 90", 400)
    return jsonify({"items": ss.emerging_issues(g.user, days=days)})


@bp.get("/similarity/stats")
@require_roles("manager", "admin")
def stats():
    from ..ai import embeddings

    return jsonify({"relationships": ss.relationship_stats(), "index_size": embeddings.index.size,
                    "thresholds": {k: v for k, v in current_app.config.items() if k.startswith("SIMILARITY_")},
                    "pending_embeddings": db.session.execute(db.text(
                        "SELECT COUNT(*) FROM support_requests WHERE embedding_status IN ('pending','failed')")).scalar()})
