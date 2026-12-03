import pytest
from pydantic import ValidationError

from app.ai import prioritiser, rules
from app.ai.base import AIAnalysisResult
from app.ai.providers import get_provider
from app.extensions import db
from app.models import SupportRequest

from .conftest import make_ticket

GOOD = {"category": "Security", "recommended_priority": "Critical", "severity": "High",
        "business_impact": "High", "time_sensitivity": "High",
        "reasoning": "Possible unauthorised access.", "suggested_action": "Escalate to security."}


# ---------- Pydantic validation of AI output ----------
def test_valid_ai_output_parses():
    assert AIAnalysisResult.model_validate(GOOD).recommended_priority == "Critical"


@pytest.mark.parametrize("patch", [
    {"recommended_priority": "Urgent"}, {"category": "Made Up"}, {"severity": "Extreme"},
    {"reasoning": ""}, {"suggested_action": None},
])
def test_invalid_ai_output_rejected(patch):
    with pytest.raises(ValidationError):
        AIAnalysisResult.model_validate({**GOOD, **patch})


def test_missing_field_rejected():
    bad = dict(GOOD)
    bad.pop("business_impact")
    with pytest.raises(ValidationError):
        AIAnalysisResult.model_validate(bad)


# ---------- deterministic rules ----------
@pytest.mark.parametrize("text,rule,priority", [
    ("My account has been accessed by someone else. I got a login notification from an unknown location.", "account_compromise", "Critical"),
    ("I think my account was hacked", "account_compromise", "Critical"),
    ("There is an unauthorized transaction on my card", "fraud_or_breach", "Critical"),
    ("The website is down and multiple customers cannot place orders", "widespread_outage", "Critical"),
    ("The website is not loading for me", "service_outage", "High"),
    ("Payment deducted but order not confirmed", "payment_deducted", "High"),
    ("I was charged twice this month", "payment_deducted", "High"),
    ("Password reset email never arrives and I cannot log in", "account_lockout", "Medium"),
    ("My delivery is delayed by a week", "delivery_delay", "Medium"),
])
def test_rules_fire(text, rule, priority):
    hits = rules.evaluate(text)
    assert rule in [h.name for h in hits]
    assert max(rules.PRIORITY_RANK[h.priority] for h in hits) == rules.PRIORITY_RANK[priority]


def test_widespread_outage_subsumes_plain_outage():
    names = [h.name for h in rules.evaluate("The website is down and many customers cannot log in")]
    assert "widespread_outage" in names and "service_outage" not in names


@pytest.mark.parametrize("text", ["How do I change my billing address?", "Please add a dark mode", "Thanks for the great service"])
def test_benign_text_triggers_no_rules(text):
    assert rules.evaluate(text) == []


# ---------- hybrid prioritiser ----------
def test_rule_floor_overrides_low_llm(world, fake_ai):
    a = prioritiser.analyse("Help", "Someone else accessed my account from an unknown location.")
    assert a.result.recommended_priority == "Critical" and a.source == "llm+rules"
    assert "account_compromise" in a.rules_triggered and "rule" in a.result.reasoning.lower()


def test_llm_can_raise_above_rule_floor(world, fake_ai):
    fake_ai.analysis_override = {**GOOD, "category": "Delivery", "recommended_priority": "High"}
    a = prioritiser.analyse("Late order", "My delivery is delayed by a week.")  # rule floor Medium
    assert a.result.recommended_priority == "High"


def test_llm_result_is_kept_when_no_rule_applies(world, fake_ai):
    fake_ai.analysis_override = {**GOOD, "category": "Technical Issue", "recommended_priority": "High"}
    a = prioritiser.analyse("Slow", "Reports take longer than they used to.")
    assert a.result.recommended_priority == "High" and a.rules_triggered == []


def test_provider_failure_falls_back_to_rules_only(world, fake_ai):
    fake_ai.fail = True
    a = prioritiser.analyse("Hacked", "My account was hacked.")
    assert a.source == "rules_only" and a.ai_error and a.result.recommended_priority == "Critical"


def test_urgency_words_bump_rules_only_priority(world, fake_ai):
    fake_ai.fail = True
    a = prioritiser.analyse("Late", "My delivery is delayed, please help ASAP.")
    assert a.result.recommended_priority == "High"


def test_outage_cluster_rule_uses_database(world, fake_ai):
    for i in range(3):
        make_ticket(world.c1, f"Outage {i}", "High", "New", "Service Outage", hours_ago=0.2)
    db.session.commit()
    a = prioritiser.analyse("Site down", "The website is not loading for me.")
    assert a.result.recommended_priority == "Critical" and "outage_cluster" in a.rules_triggered


def test_unknown_provider_is_reported(app):
    from app.ai.base import AIProviderError
    app.config["AI_PROVIDER"] = "nonexistent"
    try:
        with app.app_context(), pytest.raises(AIProviderError):
            get_provider()
    finally:
        app.config["AI_PROVIDER"] = "fake"


def test_gemini_requires_api_key():
    from app.ai.base import AIProviderError
    from app.ai.gemini import GeminiProvider
    with pytest.raises(AIProviderError):
        GeminiProvider("", "gemini-3.5-flash-lite")


# ---------- endpoint ----------
def test_analyse_ticket_endpoint_returns_structure_and_stores_nothing(client, world, a1_h, ctx):
    before = SupportRequest.query.count()
    r = client.post("/api/ai/analyse-ticket", headers=a1_h, json={
        "subject": "Account", "description": "My account has been accessed by someone else, unknown location."})
    d = r.get_json()
    assert r.status_code == 200
    assert d["recommended_priority"] == "Critical" and d["category"] == "Security"
    assert {"severity", "business_impact", "time_sensitivity", "reasoning", "suggested_action", "source"} <= set(d)
    assert "confidence" not in d
    assert SupportRequest.query.count() == before


def test_analyse_ticket_endpoint_survives_provider_failure(client, world, a1_h, fake_ai):
    fake_ai.fail = True
    r = client.post("/api/ai/analyse-ticket", headers=a1_h, json={"description": "My account was hacked badly."})
    assert r.status_code == 200 and r.get_json()["source"] == "rules_only"


def test_analyse_ticket_requires_auth_and_valid_body(client, world, a1_h):
    assert client.post("/api/ai/analyse-ticket", json={"description": "long enough text"}).status_code == 401
    assert client.post("/api/ai/analyse-ticket", headers=a1_h, json={"description": "x"}).status_code == 422
