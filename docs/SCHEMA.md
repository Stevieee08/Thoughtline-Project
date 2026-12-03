# Database schema (MySQL 8, utf8mb4)

Managed by Alembic (`backend/migrations`). All timestamps are naive UTC.

| Table | Key columns / constraints |
|---|---|
| `departments` | `id`, `name` UNIQUE |
| `employees` | `email` UNIQUE, `password_hash` (scrypt), `role` (agent/manager/admin, indexed), `department_id` FK, `is_active` |
| `customers` | `email` UNIQUE, `name` indexed, `phone` |
| `support_requests` | `customer_id` FK, `category`, **`priority`** (employee-approved), `status` (independent field), `assigned_employee_id` FK, `escalated`, `created_at`, `updated_at`, `due_at`, `resolved_at`. Indexes on category, priority, status, assignee, created/updated/due, plus composites `(status, priority)` and `(customer_id, status)` |
| `request_history` | `request_id` FK (cascade), `updated_by` FK, `event_type` (created/status_change/priority_change/assignment/comment/escalation/update), previous/new status, priority, assignee, `comment`, `override_reason` |
| `ai_analysis` | `request_id` FK, model name/version, `source` (llm+rules / rules_only), recommended category & priority, severity, business_impact, time_sensitivity, reasoning, suggested_action, `rules_triggered` (JSON). Written once, never updated, so the AI recommendation stays separate from the approved priority |
| `audit_logs` | `employee_id`, `action` (indexed), `entity_type`, `entity_id`, `details`, `created_at` |
| `sla_rules` | `priority` UNIQUE, `resolve_hours`, `warn_hours` |
| `token_denylist` | `jti` UNIQUE, `expires_at` (revoked JWTs) |

Additions beyond the suggested schema: `escalated`, `event_type`/`override_reason`/assignee columns on history, `source`/`rules_triggered` on `ai_analysis`, `sla_rules`, `token_denylist`.
