# Architecture

```
 Browser (React SPA)
   │  Axios services (Bearer JWT)
   ▼
 Flask app (factory)            routes/  → thin HTTP layer, Pydantic validation
   ├─ utils/rbac.py             login_required / require_roles (backend enforcement)
   ├─ services/                 request_service (visibility scope + mutations + history + audit),
   │                            dashboard_service, sla_service, audit_service, auth_service
   ├─ ai/                       base (AIProvider, Pydantic result) · rules · prioritiser (hybrid)
   │                            gemini · fake · tools (allowlist) · assistant
   └─ models/ (SQLAlchemy) ───► MySQL 8
                         AIProvider ───► Gemini API (only outbound dependency)
```

Key decisions
- **Visibility scope in one place** (`request_service.scope`): used by list, detail, dashboard, customers and every AI tool, so the assistant cannot see more than the user.
- **Hybrid priority**: `final = max(rule floor, LLM)`; rules alone if the LLM fails. AI output is Pydantic-validated before storage.
- **Audit trail**: every mutation writes `request_history` (per ticket) and `audit_logs` (global) in the same transaction.
- **Provider abstraction**: add a provider in `ai/providers.py`; nothing else changes.
- **Scaling the AI step**: today analysis runs synchronously in the request (bounded by one LLM call). For high volume, create the ticket immediately with a rules-only analysis, enqueue an `analyse(ticket_id)` job on a message queue (Celery + Redis/RabbitMQ), and have the worker append an `ai_analysis` row and notify the UI. Not implemented and not load-tested.
