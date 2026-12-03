import json

from ..extensions import db
from ..models import AuditLog


def audit(action: str, entity_type: str, entity_id=None, details=None, employee_id=None):
    """Stage an audit row in the current session; the caller commits it with its own transaction."""
    from flask import g

    if employee_id is None:
        user = getattr(g, "user", None)
        employee_id = user.id if user else None
    if details is not None and not isinstance(details, str):
        details = json.dumps(details, default=str)
    db.session.add(AuditLog(employee_id=employee_id, action=action, entity_type=entity_type,
                            entity_id=entity_id, details=details))
