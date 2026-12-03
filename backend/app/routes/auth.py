from datetime import UTC, datetime

from flask import Blueprint, g, jsonify, request
from pydantic import BaseModel, ConfigDict, Field

from ..errors import AppError
from ..extensions import db, limiter
from ..models import Employee, TokenDenylist
from ..services.audit_service import audit
from ..services.auth_service import create_token
from ..utils.rbac import login_required, purge_expired_tokens

bp = Blueprint("auth", __name__)


class LoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=190, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=200)


@bp.post("/login")
@limiter.limit("10 per minute")
def login():
    data = LoginIn.model_validate(request.get_json(silent=True) or {})
    user = db.session.query(Employee).filter(db.func.lower(Employee.email) == data.email.lower()).first()
    if not user or not user.is_active or not user.check_password(data.password):
        audit("auth.login_failed", "employee", None, {"email": data.email}, employee_id=None)
        db.session.commit()
        raise AppError("Invalid email or password", 401, "invalid_credentials")
    token, claims = create_token(user)
    audit("auth.login", "employee", user.id, employee_id=user.id)
    db.session.commit()
    return jsonify({"token": token, "expires_at": claims["exp"].isoformat(), "user": user.to_dict()})


@bp.post("/logout")
@login_required
def logout():
    exp = datetime.fromtimestamp(g.claims["exp"], tz=UTC).replace(tzinfo=None)
    db.session.add(TokenDenylist(jti=g.claims["jti"], expires_at=exp))
    purge_expired_tokens()
    audit("auth.logout", "employee", g.user.id)
    db.session.commit()
    return jsonify({"message": "Logged out"})


@bp.get("/me")
@login_required
def me():
    return jsonify({"user": g.user.to_dict()})
