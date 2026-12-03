"""Deterministic business rules. They set a *floor* on priority regardless of what the LLM says."""
import re
from dataclasses import dataclass

from ..constants import PRIORITIES, PRIORITY_RANK


@dataclass(frozen=True)
class Rule:
    name: str
    pattern: re.Pattern
    priority: str
    category: str
    rationale: str
    action: str


def _r(p):
    return re.compile(p, re.IGNORECASE | re.DOTALL)


RULES = [
    Rule("account_compromise",
         _r(r"someone else.*(access|logg|using)|accessed by (someone|another|an unknown)|unauthori[sz]ed (access|login|log-in)|"
            r"\bhack(ed|ing)\b|compromis(ed|e)|unknown (location|device)|suspicious (login|log-in|activity|sign-?in)|"
            r"(login|sign-?in) notification.*(unknown|not me|didn.?t)|account (was )?(taken over|stolen)"),
         "Critical", "Security",
         "The complaint indicates possible unauthorised access to a customer account.",
         "Escalate immediately to the security support team and lock the account pending verification."),
    Rule("fraud_or_breach",
         _r(r"\bfraud(ulent)?\b|unauthori[sz]ed (transaction|charge|payment|purchase)|data (breach|leak)|stolen (card|identity|data)|"
            r"identity theft"),
         "Critical", "Security",
         "Possible fraud or data exposure, which carries financial and legal risk.",
         "Escalate to security/fraud team immediately and advise the customer on protective steps."),
    Rule("widespread_outage",
         _r(r"(website|site|app|service|platform|system|portal|api|checkout)\b.{0,60}(down|unavailable|not (loading|working|responding)|outage|offline|unreachable)"
            r".{0,200}(multiple|many|several|all|other|numerous) (customers|users|people)|"
            r"(multiple|many|several|all|numerous) (customers|users|people).{0,200}(down|unavailable|cannot|can.?t|unable|outage)|"
            r"\beveryone\b.{0,60}(cannot|can.?t|unable|down)|widespread outage"),
         "Critical", "Service Outage",
         "The complaint describes a service outage affecting multiple customers.",
         "Page the on-call engineer, open an incident, and link related tickets."),
    Rule("service_outage",
         _r(r"(website|site|app|service|platform|system|portal|api|checkout)\b.{0,60}(down|unavailable|not (loading|working|responding)|outage|offline|unreachable)|"
            r"\boutage\b"),
         "High", "Service Outage",
         "The customer reports that a service is unavailable.",
         "Check service status; if others are affected, raise to Critical and open an incident."),
    Rule("payment_deducted",
         _r(r"(charged|deducted|debited|billed).{0,80}(twice|double|but|not (confirmed|received|processed)|no (order|confirmation))|"
            r"payment (deducted|failed but)|money (was )?(taken|deducted)|double charge"),
         "High", "Payment and Billing",
         "The customer was charged without receiving the expected outcome, a direct financial impact.",
         "Verify the transaction in the payment system and refund or complete the order."),
    Rule("legal_threat",
         _r(r"\b(lawyer|legal action|sue|chargeback|regulator|consumer court)\b"),
         "High", "General Complaint",
         "The customer is threatening legal or chargeback action.",
         "Route to a senior agent or manager and respond promptly."),
    Rule("account_lockout",
         _r(r"(can.?t|cannot|unable to|not able to|fail(ed|s)? to) (log ?in|sign ?in|access (my )?account)|locked out|password reset.{0,40}(fail|not (work|arriv|receiv))|reset (link|email).{0,40}(not|never)"),
         "Medium", "Account Access",
         "The customer cannot access their account.",
         "Verify identity and reset credentials manually if the self-service flow is failing."),
    Rule("delivery_delay",
         _r(r"(delivery|order|parcel|package|shipment).{0,60}(late|delayed|not (arrived|delivered|received)|missing|lost)|still (waiting|not (arrived|delivered))"),
         "Medium", "Delivery",
         "The customer reports a delayed or missing delivery.",
         "Check carrier tracking and update the customer with a revised ETA."),
]

URGENCY = _r(r"\b(urgent(ly)?|asap|immediately|emergency|right now|critical)\b")


def bump(priority: str) -> str:
    return PRIORITIES[max(0, PRIORITIES.index(priority) - 1)]


def max_priority(a: str, b: str) -> str:
    return a if PRIORITY_RANK[a] >= PRIORITY_RANK[b] else b


def evaluate(text: str) -> list[Rule]:
    hits = [r for r in RULES if r.pattern.search(text)]
    # a widespread outage subsumes the plain outage rule
    if any(h.name == "widespread_outage" for h in hits):
        hits = [h for h in hits if h.name != "service_outage"]
    return hits
