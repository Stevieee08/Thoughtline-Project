from flask import Blueprint, g, jsonify, request

from ..errors import AppError
from ..extensions import db
from ..models import Notification
from ..utils.rbac import login_required

bp = Blueprint("notifications", __name__)


@bp.get("/notifications")
@login_required
def list_notifications():
    q = db.session.query(Notification).filter_by(employee_id=g.user.id)
    if request.args.get("unread") == "true":
        q = q.filter_by(is_read=False)
    items = q.order_by(Notification.id.desc()).limit(30).all()
    unread = db.session.query(Notification).filter_by(employee_id=g.user.id, is_read=False).count()
    return jsonify({"items": [n.to_dict() for n in items], "unread_count": unread})


@bp.post("/notifications/<int:nid>/read")
@login_required
def mark_read(nid):
    n = db.session.get(Notification, nid)
    if not n or n.employee_id != g.user.id:  # users can only touch their own notifications
        raise AppError("Notification not found", 404, "not_found")
    n.is_read = True
    db.session.commit()
    return jsonify(n.to_dict())


@bp.post("/notifications/read-all")
@login_required
def mark_all_read():
    n = (db.session.query(Notification).filter_by(employee_id=g.user.id, is_read=False)
         .update({"is_read": True}))
    db.session.commit()
    return jsonify({"updated": n})
