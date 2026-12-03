import json

from ..extensions import db
from .base import iso, utcnow


class SupportRequest(db.Model):
    __tablename__ = "support_requests"
    id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False, index=True)
    subject = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(40), nullable=False, index=True)
    priority = db.Column(db.String(10), nullable=False, index=True)  # employee-approved priority
    status = db.Column(db.String(30), nullable=False, default="New", index=True)
    assigned_employee_id = db.Column(db.Integer, db.ForeignKey("employees.id", ondelete="SET NULL"), index=True)
    escalated = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow, index=True)
    due_at = db.Column(db.DateTime, index=True)
    resolved_at = db.Column(db.DateTime)
    # response SLA (first meaningful employee action), tracked separately from resolution SLA (due_at)
    response_due_at = db.Column(db.DateTime)
    first_response_at = db.Column(db.DateTime)
    # latest SLA risk assessment (denormalised for fast dashboard queries; full history in sla_risk_predictions)
    sla_risk_score = db.Column(db.SmallInteger)
    sla_risk_level = db.Column(db.String(10))
    sla_risk_updated_at = db.Column(db.DateTime)
    # duplicate handling / issue grouping
    merged_into_id = db.Column(db.Integer, db.ForeignKey("support_requests.id", ondelete="SET NULL"), index=True)
    issue_group_id = db.Column(db.Integer, db.ForeignKey("issue_groups.id", ondelete="SET NULL"), index=True)
    embedding_status = db.Column(db.String(12), nullable=False, default="pending")  # pending|done|failed|skipped

    customer = db.relationship("Customer", backref="requests")
    assignee = db.relationship("Employee", foreign_keys=[assigned_employee_id])
    history = db.relationship("RequestHistory", backref="request", order_by="RequestHistory.id",
                              cascade="all, delete-orphan")
    analyses = db.relationship("AIAnalysis", backref="request", order_by="AIAnalysis.id",
                               cascade="all, delete-orphan")

    __table_args__ = (
        db.Index("ix_requests_status_priority", "status", "priority"),
        db.Index("ix_requests_customer_status", "customer_id", "status"),
        db.Index("ix_requests_risk", "sla_risk_level", "sla_risk_score"),
    )

    def latest_analysis(self):
        return self.analyses[-1] if self.analyses else None

    def to_dict(self, detail=False):
        from ..services.sla_service import is_overdue

        d = {
            "id": self.id, "customer_id": self.customer_id,
            "customer_name": self.customer.name if self.customer else None,
            "subject": self.subject, "category": self.category, "priority": self.priority,
            "status": self.status, "assigned_employee_id": self.assigned_employee_id,
            "assigned_employee_name": self.assignee.name if self.assignee else None,
            "escalated": self.escalated, "created_at": iso(self.created_at),
            "updated_at": iso(self.updated_at), "due_at": iso(self.due_at),
            "resolved_at": iso(self.resolved_at), "is_overdue": is_overdue(self),
            "response_due_at": iso(self.response_due_at), "first_response_at": iso(self.first_response_at),
            "sla_risk_score": self.sla_risk_score, "sla_risk_level": self.sla_risk_level,
            "merged_into_id": self.merged_into_id, "issue_group_id": self.issue_group_id,
        }
        if detail:
            a = self.latest_analysis()
            d["description"] = self.description
            d["customer"] = self.customer.to_dict() if self.customer else None
            d["ai_analysis"] = a.to_dict() if a else None
            d["embedding_status"] = self.embedding_status
        return d


class RequestHistory(db.Model):
    __tablename__ = "request_history"
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("support_requests.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    updated_by = db.Column(db.Integer, db.ForeignKey("employees.id", ondelete="SET NULL"))
    event_type = db.Column(db.String(30), nullable=False, default="update")
    previous_status = db.Column(db.String(30))
    new_status = db.Column(db.String(30))
    previous_priority = db.Column(db.String(10))
    new_priority = db.Column(db.String(10))
    previous_assignee_id = db.Column(db.Integer)
    new_assignee_id = db.Column(db.Integer)
    comment = db.Column(db.Text)
    override_reason = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    author = db.relationship("Employee")

    def to_dict(self):
        return {
            "id": self.id, "request_id": self.request_id, "event_type": self.event_type,
            "updated_by": self.updated_by,
            "updated_by_name": self.author.name if self.author else "System",
            "previous_status": self.previous_status, "new_status": self.new_status,
            "previous_priority": self.previous_priority, "new_priority": self.new_priority,
            "previous_assignee_id": self.previous_assignee_id, "new_assignee_id": self.new_assignee_id,
            "comment": self.comment, "override_reason": self.override_reason,
            "created_at": iso(self.created_at),
        }


class AIAnalysis(db.Model):
    """Immutable record of what the AI/rules recommended. Never edited after creation."""

    __tablename__ = "ai_analysis"
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("support_requests.id", ondelete="CASCADE"),
                           nullable=False, index=True)
    model_name = db.Column(db.String(80), nullable=False)
    model_version = db.Column(db.String(80))
    source = db.Column(db.String(20), nullable=False, default="llm+rules")  # llm+rules | rules_only
    recommended_category = db.Column(db.String(40), nullable=False)
    recommended_priority = db.Column(db.String(10), nullable=False)
    severity = db.Column(db.String(10))
    business_impact = db.Column(db.String(10))
    time_sensitivity = db.Column(db.String(10))
    reasoning = db.Column(db.Text)
    suggested_action = db.Column(db.Text)
    rules_triggered = db.Column(db.Text)  # JSON list of rule names
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def to_dict(self):
        return {
            "id": self.id, "model_name": self.model_name, "model_version": self.model_version,
            "source": self.source, "recommended_category": self.recommended_category,
            "recommended_priority": self.recommended_priority, "severity": self.severity,
            "business_impact": self.business_impact, "time_sensitivity": self.time_sensitivity,
            "reasoning": self.reasoning, "suggested_action": self.suggested_action,
            "rules_triggered": json.loads(self.rules_triggered) if self.rules_triggered else [],
            "created_at": iso(self.created_at),
        }


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(60), nullable=False, index=True)
    entity_type = db.Column(db.String(40), nullable=False)
    entity_id = db.Column(db.Integer)
    details = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    employee = db.relationship("Employee")

    def to_dict(self):
        return {"id": self.id, "employee_id": self.employee_id,
                "employee_name": self.employee.name if self.employee else None,
                "action": self.action, "entity_type": self.entity_type, "entity_id": self.entity_id,
                "details": self.details, "created_at": iso(self.created_at)}


class SLARule(db.Model):
    __tablename__ = "sla_rules"
    id = db.Column(db.Integer, primary_key=True)
    priority = db.Column(db.String(10), nullable=False, unique=True)
    resolve_hours = db.Column(db.Integer, nullable=False)
    warn_hours = db.Column(db.Integer, nullable=False, default=2)  # "approaching due" window
    response_hours = db.Column(db.Integer, nullable=False, default=8)  # first-response target
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    def to_dict(self):
        return {"id": self.id, "priority": self.priority, "resolve_hours": self.resolve_hours,
                "warn_hours": self.warn_hours, "response_hours": self.response_hours}


class TokenDenylist(db.Model):
    __tablename__ = "token_denylist"
    id = db.Column(db.Integer, primary_key=True)
    jti = db.Column(db.String(64), nullable=False, unique=True)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)
