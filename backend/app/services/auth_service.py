import uuid
from datetime import UTC, datetime, timedelta

import jwt
from flask import current_app

from ..errors import AppError


def create_token(employee) -> tuple[str, dict]:
    now = datetime.now(UTC)
    exp = now + timedelta(minutes=current_app.config["JWT_EXPIRES_MINUTES"])
    claims = {"sub": str(employee.id), "role": employee.role, "jti": uuid.uuid4().hex,
              "iat": now, "exp": exp}
    return jwt.encode(claims, current_app.config["SECRET_KEY"], algorithm="HS256"), claims


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise AppError("Session expired, please log in again", 401, "token_expired")
    except jwt.PyJWTError:
        raise AppError("Invalid authentication token", 401, "unauthorized")
