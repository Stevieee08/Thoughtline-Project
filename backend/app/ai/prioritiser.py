"""Hybrid prioritisation: LLM analysis + deterministic business rules.

Final recommended priority = max(rule floor, LLM recommendation, urgency bump of rules).
If the LLM is unavailable or returns invalid output, the rule engine alone produces the
recommendation (source="rules_only") so ticket creation never blocks on the AI provider.
"""
import logging
from dataclasses import dataclass, field
from datetime import timedelta

from pydantic import ValidationError

from ..constants import OPEN_STATUSES
from ..extensions import db
from ..models.base import utcnow
from . import rules
from .base import AIAnalysisResult, AIProvider, AIProviderError
from .providers import get_provider

log = logging.getLogger("support.ai")

LEVEL_BY_PRIORITY = {"Critical": "High", "High": "High", "Medium": "Medium", "Low": "Low"}


@dataclass
class Analysis:
    result: AIAnalysisResult
    source: str  # "llm+rules" | "rules_only"
    model_name: str
    model_version: str | None
    rules_triggered: list[str] = field(default_factory=list)
    ai_error: str | None = None


def _outage_cluster() -> bool:
    """DB-backed rule: several open Service Outage tickets in the last hour => treat as widespread."""
    from ..models import SupportRequest

    since = utcnow() - timedelta(hours=1)
    n = (db.session.query(SupportRequest.id)
         .filter(SupportRequest.category == "Service Outage",
                 SupportRequest.status.in_(OPEN_STATUSES),
                 SupportRequest.created_at >= since).count())
    return n >= 3


def _rules_only(text: str, hits) -> AIAnalysisResult:
    top = max(hits, key=lambda r: rules.PRIORITY_RANK[r.priority]) if hits else None
    priority = top.priority if top else "Medium"
    if rules.URGENCY.search(text):
        priority = rules.bump(priority)
    return AIAnalysisResult(
        category=top.category if top else "Other",
        recommended_priority=priority,
        severity=LEVEL_BY_PRIORITY[priority], business_impact=LEVEL_BY_PRIORITY[priority],
        time_sensitivity="High" if priority in ("Critical", "High") else "Medium",
        reasoning=(top.rationale if top else "No automated risk signals were detected; defaulting to Medium for human review.")
        + " (Rule-based assessment; AI analysis unavailable.)",
        suggested_action=top.action if top else "Review the complaint and set a priority manually.",
    )


def analyse(subject: str, description: str, provider: AIProvider | None = None) -> Analysis:
    text = f"{subject}\n{description}"
    hits = rules.evaluate(text)
    triggered = [h.name for h in hits]
    plain_outage = not any(h.name == "widespread_outage" for h in hits) and any(h.name == "service_outage" for h in hits)
    if plain_outage and _outage_cluster():
        triggered.append("outage_cluster")
        hits = [h for h in rules.RULES if h.name == "widespread_outage"] + hits

    ai_error = None
    llm = None
    try:
        provider = provider or get_provider()
        llm = AIAnalysisResult.model_validate(provider.analyse_ticket(subject, description))
    except (AIProviderError, ValidationError, ValueError) as e:
        ai_error = str(e)[:200]
        log.warning("AI analysis unavailable, using rules only: %s", ai_error)

    if llm is None:
        return Analysis(_rules_only(text, hits), "rules_only", "rules-engine", "1", triggered, ai_error)

    floor = max((h.priority for h in hits), key=lambda p: rules.PRIORITY_RANK[p], default="Low")
    final = rules.max_priority(llm.recommended_priority, floor)
    data = llm.model_dump()
    if final != llm.recommended_priority:
        top = max(hits, key=lambda r: rules.PRIORITY_RANK[r.priority])
        data["recommended_priority"] = final
        data["reasoning"] = f"{top.rationale} (Business rule '{top.name}' raised priority from {llm.recommended_priority} to {final}.) {llm.reasoning}"[:1500]
        data["suggested_action"] = top.action
        if top.category in ("Security", "Service Outage"):
            data["category"] = top.category
        data["severity"] = LEVEL_BY_PRIORITY[final]
        data["time_sensitivity"] = "High"
    return Analysis(AIAnalysisResult.model_validate(data), "llm+rules", provider.name,
                    getattr(provider, "model", None), triggered)
