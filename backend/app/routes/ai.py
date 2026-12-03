from typing import Literal

from flask import Blueprint, g, jsonify, request
from pydantic import BaseModel, ConfigDict, Field

from ..ai import assistant, prioritiser
from ..ai.base import AIProviderError
from ..errors import AppError
from ..extensions import db, limiter
from ..schemas.requests import AnalyseIn
from ..services.audit_service import audit
from ..utils.rbac import login_required

bp = Blueprint("ai", __name__)


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


@bp.post("/analyse-ticket")
@login_required
@limiter.limit("20 per minute")
def analyse_ticket():
    """Preview analysis for a draft complaint; nothing is stored."""
    data = AnalyseIn.model_validate(request.get_json(silent=True) or {})
    a = prioritiser.analyse(data.subject, data.description)
    return jsonify({**a.result.model_dump(), "source": a.source, "model_name": a.model_name,
                    "rules_triggered": a.rules_triggered, "ai_error": a.ai_error})


@bp.post("/chat")
@login_required
@limiter.limit("20 per minute")
def chat():
    data = ChatIn.model_validate(request.get_json(silent=True) or {})
    history = [m.model_dump() for m in data.history]
    user_id = g.user.id
    try:
        text, calls = assistant.answer(g.user, data.message, history)
    except AIProviderError as e:
        db.session.rollback()
        audit("ai.chat_failed", "ai_chat", None, {"error": str(e)[:200]}, employee_id=user_id)
        db.session.commit()
        raise AppError("The AI assistant is currently unavailable. The rest of the application still works; "
                       "please try again shortly.", 503, "ai_unavailable")
    audit("ai.chat", "ai_chat", None, {"tools": [c["name"] for c in calls]}, employee_id=user_id)
    db.session.commit()
    return jsonify({"answer": text, "tool_calls": calls})
