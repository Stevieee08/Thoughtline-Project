# API reference

Base URL `http://localhost:5000/api`. JSON in/out. Auth: `Authorization: Bearer <token>` from `POST /auth/login`.
Errors: `{"error": {"code": "...", "message": "...", "details": [...]}}` with 400/401/403/404/409/422/429/503; never a stack trace.
Lists are paginated: `?page=1&per_page=20` (max 100) → `{items, page, per_page, total, pages}`.

| Method & path | Roles | Notes |
|---|---|---|
| `POST /auth/login` | public | 10/min/IP. `{email,password}` → `{token,user}` |
| `POST /auth/logout` | any | revokes the token (denylist) |
| `GET /auth/me` | any | |
| `GET /health` | public | DB ping |
| `GET /dashboard/stats` | any | total/new/critical/high/in_progress/unresolved/overdue/resolved/unassigned/approaching_due/long_running |
| `GET /dashboard/{priority,status,category}-distribution` | any | |
| `GET /dashboard/{recent-requests,recently-updated,attention,overdue}` | any | top 8 |
| `GET /dashboard/workload` | manager, admin | open/overdue per employee |
| `GET /requests` | any (agents scoped) | `q, priority, status, category` (comma lists), `assigned_employee_id` (id or `unassigned`), `customer_id`, `overdue=true`, `unresolved=true`, `escalated=true`, `sort_by` (created_at, updated_at, due_at, id, priority), `order` |
| `POST /requests` | any | `customer_id` or `new_customer`, `subject`, `description`, optional `category`, `priority`, `override_reason`. Runs AI analysis; response adds `ai_status` (`llm+rules`/`rules_only`) |
| `GET /requests/{id}` | any (scoped) | includes customer + latest AI analysis |
| `PUT /requests/{id}` | assignee, manager, admin | subject, description, category |
| `PATCH /requests/{id}/status` | assignee, manager, admin | `{status, comment?}` |
| `PATCH /requests/{id}/priority` | manager, admin | `{priority, reason?}`, recomputes SLA due date; reason stored as override when it differs from AI |
| `PATCH /requests/{id}/assign` | manager/admin: anyone; agent: self-claim of unassigned only | `{employee_id|null}` |
| `POST /requests/{id}/escalate` | manager, admin | raises to Critical |
| `GET /requests/{id}/history` · `POST /requests/{id}/comments` | any (scoped) | |
| `GET /customers` · `GET /customers/{id}` · `GET /customers/{id}/requests` | any (counts scoped for agents) | |
| `GET /employees` | any (non-admins: active only, no email) · `POST`, `PUT /employees/{id}` admin | |
| `GET /departments` | any | |
| `GET /sla-rules` any · `PUT /sla-rules/{priority}?recalculate=true` admin | | |
| `GET /audit-logs` · `GET /settings` | admin | settings never include secrets |
| `POST /ai/analyse-ticket` | any | 20/min; preview only, stores nothing |
| `POST /ai/chat` | any | 20/min; `{message, history[]}` → `{answer, tool_calls}`; 503 `ai_unavailable` if provider down |

Agents can see only tickets assigned to them or unassigned; other tickets return 404.
