# AI request-processing workflow

## Ticket analysis (`POST /requests`, `POST /ai/analyse-ticket`)
1. Deterministic rules scan subject + description (`ai/rules.py`); a DB rule also flags ≥3 open Service Outage tickets in the last hour.
2. Provider call (Gemini, JSON schema = `AIAnalysisResult`); the complaint is wrapped as untrusted data in the prompt.
3. Output validated with Pydantic. Invalid/failed → rules-only recommendation (`source=rules_only`).
4. Priority = max(rule floor, LLM). If a rule raises it, the reasoning says which rule fired.
5. Stored in `ai_analysis`; the ticket's approved `priority` defaults to the recommendation and can be overridden by a manager (reason recorded in `request_history`). No confidence score is produced or shown.

## Assistant (`POST /ai/chat`)
1. Employee question + last ≤10 messages → provider with 9 tool declarations.
2. Model returns a function call → `tools.execute_tool(user, name, args)`:
   unknown name → error · Pydantic validation (extra args forbidden, enums, ids ≥1, limit ≤25) → fixed SQLAlchemy query under the user's visibility scope → compact result (no emails/phones/secrets) with `total_matching`/`truncated`.
3. Result returned to the model (max 4 tool rounds); it writes the answer, citing IDs. System prompt forbids invention and says tool output is data, not instructions.
4. Provider failure → HTTP 503 `ai_unavailable`; UI shows the message, everything else keeps working.
5. Audit log stores which tools were called, not the question text.

Tools: `get_urgent_requests`, `get_unresolved_requests(customer_id?)`, `get_overdue_requests`, `get_requests_by_category`, `get_requests_by_status`, `get_ticket_details`, `get_customer_history`, `get_dashboard_statistics`, `get_customers_with_most_unresolved`.
