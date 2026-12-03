from flask import Blueprint, jsonify, request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from ..extensions import db
from ..models import AuditLog, SLARule, SupportRequest
from ..services import sla_service
from ..services.audit_service import audit
from ..utils.pagination import paginate
from ..utils.rbac import login_required, require_roles

bp = Blueprint("admin", __name__)


class SLAUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolve_hours: int = Field(ge=1, le=24 * 90)
    warn_hours: int = Field(ge=0, le=24 * 30)
    response_hours: int | None = Field(default=None, ge=1, le=24 * 30)


@bp.get("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ok", "database": "up"})
    except Exception:  # noqa: BLE001 - health probe must never raise
        return jsonify({"status": "degraded", "database": "down"}), 503


@bp.get("/sla-rules")
@login_required
def list_sla():
    return jsonify({"items": [r.to_dict() for r in db.session.query(SLARule).all()]})


@bp.put("/sla-rules/<priority>")
@require_roles("admin")
def update_sla(priority):
    from ..errors import AppError
    rule = db.session.query(SLARule).filter_by(priority=priority).first()
    if not rule:
        raise AppError("SLA rule not found", 404, "not_found")
    data = SLAUpdate.model_validate(request.get_json(silent=True) or {})
    old = rule.resolve_hours
    rule.resolve_hours, rule.warn_hours = data.resolve_hours, data.warn_hours
    if data.response_hours is not None:
        rule.response_hours = data.response_hours
    db.session.flush()
    # existing open tickets keep their due_at unless asked; "recalculate" re-derives it from the new rule
    recalculated = 0
    if request.args.get("recalculate") == "true":
        from ..constants import OPEN_STATUSES
        from ..services import sla_risk

        ctx = sla_risk.build_context()
        for r in db.session.query(SupportRequest).filter(SupportRequest.priority == priority,
                                                         SupportRequest.status.in_(OPEN_STATUSES)):
            sla_service.apply_deadlines(r)  # both response and resolution deadlines
            sla_risk.refresh(r, "sla_rule_change", ctx)
            recalculated += 1
    audit("sla.update", "sla_rule", rule.id, {"priority": priority, "from": old, "to": data.resolve_hours,
                                              "recalculated": recalculated})
    db.session.commit()
    return jsonify({**rule.to_dict(), "recalculated": recalculated})


@bp.get("/audit-logs")
@require_roles("admin")
def audit_logs():
    q = db.session.query(AuditLog)
    if v := request.args.get("action"):
        q = q.filter(AuditLog.action.like(v + "%"))
    if v := request.args.get("entity_type"):
        q = q.filter(AuditLog.entity_type == v)
    return jsonify(paginate(q.order_by(AuditLog.id.desc()), lambda a: a.to_dict(), default_per_page=25))


@bp.get("/settings")
@require_roles("admin")
def settings():
    from flask import current_app
    c = current_app.config
    # never expose secrets: only whether a key is configured
    return jsonify({"ai_provider": c["AI_PROVIDER"], "ai_model": c["AI_MODEL"],
                    "ai_key_configured": bool(c.get("AI_API_KEY")), "jwt_expires_minutes": c["JWT_EXPIRES_MINUTES"],
                    "max_chat_rows": c["MAX_CHAT_ROWS"], "sla_defaults": sla_service.DEFAULT_SLA_HOURS})
