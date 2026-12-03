"""Models for predictive SLA monitoring and duplicate/related complaint detection."""
import json

from ..extensions import db
from .base import iso, utcnow


class SLARiskPrediction(db.Model):
    """One row per *change* in a ticket's assessed SLA risk (history + timestamps for evaluation)."""

    __tablename__ = "sla_risk_predictions"
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("support_requests.id", ondelete="CASCADE"), nullable=False)
    score = db.Column(db.SmallInteger, nullable=False)
    level = db.Column(db.String(10), nullable=False)
    factors = db.Column(db.Text, nullable=False)  # JSON list of {code, label, points, detail}
    features = db.Column(db.Text)  # JSON snapshot of the inputs, so a future ML model can be trained/evaluated
    model_name = db.Column(db.String(40), nullable=False)  # e.g. "rules" (NOT machine learning)
    model_version = db.Column(db.String(20), nullable=False)
    trigger = db.Column(db.String(30), nullable=False)  # create|status|priority|assign|comment|sweep|...
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (db.Index("ix_risk_pred_request_created", "request_id", "created_at"),)

    def to_dict(self):
        return {"id": self.id, "request_id": self.request_id, "score": self.score, "level": self.level,
                "factors": json.loads(self.factors), "model_name": self.model_name,
                "model_version": self.model_version, "trigger": self.trigger, "created_at": iso(self.created_at)}


class Notification(db.Model):
    __tablename__ = "notifications"
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False)
    request_id = db.Column(db.Integer, db.ForeignKey("support_requests.id", ondelete="CASCADE"))
    type = db.Column(db.String(30), nullable=False)  # sla_high_risk | potential_duplicate
    message = db.Column(db.String(500), nullable=False)
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (db.Index("ix_notifications_employee_read", "employee_id", "is_read", "id"),)

    def to_dict(self):
        return {"id": self.id, "request_id": self.request_id, "type": self.type, "message": self.message,
                "is_read": self.is_read, "created_at": iso(self.created_at)}


class TicketEmbedding(db.Model):
    """Embedding vector for a ticket's complaint text. MySQL is the source of truth; FAISS is a cache."""

    __tablename__ = "ticket_embeddings"
    request_id = db.Column(db.Integer, db.ForeignKey("support_requests.id", ondelete="CASCADE"), primary_key=True)
    model_name = db.Column(db.String(100), nullable=False)
    dim = db.Column(db.SmallInteger, nullable=False)
    vector = db.Column(db.LargeBinary, nullable=False)  # float32 little-endian, L2-normalised
    text_hash = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)


class IssueGroup(db.Model):
    """A cluster of related complaints (connected component of non-rejected relationships)."""

    __tablename__ = "issue_groups"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    summary = db.Column(db.Text)
    summary_source = db.Column(db.String(20))  # "llm" | "extractive"
    summary_updated_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    def to_dict(self):
        return {"id": self.id, "title": self.title, "summary": self.summary, "summary_source": self.summary_source,
                "summary_updated_at": iso(self.summary_updated_at), "created_at": iso(self.created_at),
                "updated_at": iso(self.updated_at)}


class TicketRelationship(db.Model):
    """A detected similarity link between two tickets. Stored once per unordered pair (a_id < b_id).

    status: pending (detected, awaiting review) | confirmed | rejected. A rejected pair is never re-proposed.
    """

    __tablename__ = "ticket_relationships"
    id = db.Column(db.Integer, primary_key=True)
    request_a_id = db.Column(db.Integer, db.ForeignKey("support_requests.id", ondelete="CASCADE"), nullable=False)
    request_b_id = db.Column(db.Integer, db.ForeignKey("support_requests.id", ondelete="CASCADE"), nullable=False)
    relation_type = db.Column(db.String(12), nullable=False)  # duplicate | related
    similarity = db.Column(db.Float, nullable=False)
    same_customer = db.Column(db.Boolean, nullable=False)
    status = db.Column(db.String(12), nullable=False, default="pending")
    detected_by = db.Column(db.String(100), nullable=False)
    detected_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("employees.id", ondelete="SET NULL"))
    reviewed_at = db.Column(db.DateTime)
    review_note = db.Column(db.String(1000))

    reviewer = db.relationship("Employee")

    __table_args__ = (
        db.UniqueConstraint("request_a_id", "request_b_id", name="uq_relationship_pair"),
        db.CheckConstraint("request_a_id < request_b_id", name="ck_relationship_order"),
        db.Index("ix_relationship_b", "request_b_id"),
        db.Index("ix_relationship_type_status", "relation_type", "status"),
    )

    def other(self, request_id):
        return self.request_b_id if self.request_a_id == request_id else self.request_a_id

    def to_dict(self):
        return {"id": self.id, "request_a_id": self.request_a_id, "request_b_id": self.request_b_id,
                "relation_type": self.relation_type, "similarity": round(self.similarity, 4),
                "same_customer": self.same_customer, "status": self.status, "detected_by": self.detected_by,
                "detected_at": iso(self.detected_at), "reviewed_by": self.reviewed_by,
                "reviewed_by_name": self.reviewer.name if self.reviewer else None,
                "reviewed_at": iso(self.reviewed_at), "review_note": self.review_note}
