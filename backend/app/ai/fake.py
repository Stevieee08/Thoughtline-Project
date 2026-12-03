"""Deterministic offline provider for tests and key-less demos (AI_PROVIDER=fake).

It is NOT an LLM: it routes questions to tools by keyword and formats the tool output verbatim,
which lets the whole tool-calling pipeline be exercised and verified without network access.
"""
import re

from .base import AIProvider, AIProviderError, ChatResult


class FakeProvider(AIProvider):
    name = "fake"
    model = "fake-1"
    _inst = None

    def __init__(self):
        self.fail = False  # tests flip this to simulate an outage
        self.analysis_override = None  # tests may set a dict to return from analyse_ticket
        self.scripted_calls = None  # tests may set [(tool, args)] to force a tool plan

    @classmethod
    def instance(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    def analyse_ticket(self, subject, description):
        if self.fail:
            raise AIProviderError("simulated provider outage")
        if self.analysis_override is not None:
            return self.analysis_override
        return {"category": "Other", "recommended_priority": "Low", "severity": "Low",
                "business_impact": "Low", "time_sensitivity": "Low",
                "reasoning": "Fake provider baseline assessment.", "suggested_action": "Review manually."}

    def summarise_issue(self, complaints):
        if self.fail:
            raise AIProviderError("simulated provider outage")
        return f"Fake summary of {len(complaints)} related complaints."

    def _plan(self, message):
        m = message.lower()
        cid = re.search(r"customer(?: id)?\s*#?(\d+)", m)
        tid = re.search(r"(?:ticket|request)\s*#?(\d+)", m)
        if tid:
            return "get_ticket_details", {"ticket_id": int(tid.group(1))}
        if cid and ("history" in m or "summar" in m):
            return "get_customer_history", {"customer_id": int(cid.group(1))}
        if cid:
            return "get_unresolved_requests", {"customer_id": int(cid.group(1))}
        if "risk" in m:
            return "get_sla_risk_requests", {"level": "High"}
        if "overdue" in m or "sla" in m:
            return "get_overdue_requests", {}
        if "most" in m and ("customer" in m):
            return "get_customers_with_most_unresolved", {}
        if "billing" in m or "payment" in m:
            return "get_requests_by_category", {"category": "Payment and Billing"}
        if "workload" in m or "summar" in m or "statistic" in m:
            return "get_dashboard_statistics", {}
        if "urgent" in m or "critical" in m or "immediate" in m:
            return "get_urgent_requests", {}
        return "get_unresolved_requests", {}

    def chat(self, history, message, tool_specs, execute_tool, system_prompt):
        if self.fail:
            raise AIProviderError("simulated provider outage")
        calls = self.scripted_calls or [self._plan(message)]
        out, rec = [], []
        for name, args in calls:
            res = execute_tool(name, args)
            rec.append({"name": name, "args": args, "ok": "error" not in res})
            out.append(_render(name, res))
        return ChatResult(answer="\n\n".join(out), tool_calls=rec)


def _render(name, res):
    if "error" in res:
        return f"I could not run `{name}`: {res['error']}"
    if "statistics" in res:
        return "Current workload: " + ", ".join(f"{k}: {v}" for k, v in res["statistics"].items())
    if "customers" in res:
        if not res["customers"]:
            return "No customers have unresolved requests."
        return "Customers with most unresolved requests:\n" + "\n".join(
            f"- Customer {c['customer_id']} ({c['customer_name']}): {c['unresolved']} unresolved" for c in res["customers"])
    tickets = res.get("tickets") or ([res["ticket"]] if "ticket" in res else [])
    if not tickets:
        return "No matching tickets were found."
    lines = [f"- Ticket #{t['id']} [{t['priority']}/{t['status']}] customer {t['customer_id']}: {t['subject']}" for t in tickets]
    return f"Found {res.get('total_matching', len(tickets))} matching ticket(s):\n" + "\n".join(lines)
