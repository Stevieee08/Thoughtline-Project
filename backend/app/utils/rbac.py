from functools import wraps

from flask import g, request

from ..errors import AppError
from ..extensions import db
from ..models import Employee, TokenDenylist
from ..models.base import utcnow
from ..services.auth_service import decode_token


def _authenticate():
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise AppError("Authentication required", 401, "unauthorized")
    claims = decode_token(header[7:])
    if db.session.query(TokenDenylist.id).filter_by(jti=claims["jti"]).first():
        raise AppError("Token has been revoked", 401, "unauthorized")
    user = db.session.get(Employee, int(claims["sub"]))
    if not user or not user.is_active:
        raise AppError("Account is disabled or does not exist", 401, "unauthorized")
    g.user, g.claims = user, claims
    return user


def login_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        _authenticate()
        return fn(*a, **kw)
    return wrapper


def require_roles(*roles):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            user = _authenticate()
            if user.role not in roles:
                raise AppError("You do not have permission to perform this action", 403, "forbidden")
            return fn(*a, **kw)
        return wrapper
    return deco


def is_privileged(user) -> bool:
    return user.role in ("manager", "admin")


def purge_expired_tokens():
    db.session.query(TokenDenylist).filter(TokenDenylist.expires_at < utcnow()).delete()
