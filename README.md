# Smart Customer Support Management System

A full-stack support platform: employees triage tickets with **AI-assisted prioritisation** (LLM + deterministic business rules), track SLAs and unresolved work, and ask an **AI assistant** questions that are answered from the live MySQL database through allowlisted backend tools.

## Features
- **Auth & RBAC**: JWT login/logout (server-side revocation), roles `agent`, `manager`, `admin`, enforced on the backend.
- **Dashboard**: live stats, priority/status/category charts (with table view), overdue + critical lists, SLA watch, employee workload.
- **Tickets**: server-side search, filters (priority, status, category, assignee, overdue), sorting, pagination; create, edit, assign, status, priority override with reason, escalate, internal notes, full activity history.
- **AI prioritisation**: Gemini analysis validated with Pydantic, combined with business rules (account compromise, fraud, widespread outage, …). AI recommendation is stored separately from the employee-approved priority. If the AI fails, ticket creation still works with a rule-based recommendation.
- **AI assistant**: Gemini function-calling over 9 read-only tools; arguments validated; results capped; permissions enforced inside each tool; never executes SQL.
- **Customers**: profile, open/resolved counts, repeated categories, complete history.
- **Admin**: employees, roles, configurable SLA rules, audit log, settings (secrets never shown).

## Stack
React 19 + Vite + TypeScript + Tailwind 4 + React Router + Recharts + Lucide + Axios · Flask + Flask-SQLAlchemy + Flask-Migrate + Flask-CORS + Flask-Limiter + PyMySQL + Pydantic · MySQL 8 · Gemini (`google-genai`) behind a provider interface · Pytest, Vitest + React Testing Library, Playwright.

## Folder structure
```
backend/  app/{models,schemas,routes,services,ai,utils}  migrations/  tests/  seed.py  scripts/  wsgi.py
frontend/ src/{components,pages,services,hooks,context,types,utils,__tests__,test}  e2e/
docs/     API.md SCHEMA.md ARCHITECTURE.md AI_WORKFLOW.md TESTING.md LIMITATIONS.md
```

## Setup
Prerequisites: Python 3.12, Node 20+, MySQL 8 (a user able to create databases).

```bash
# 1. Backend
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
cp ../.env.example .env           # then edit: DB_USER, DB_PASSWORD, SECRET_KEY, AI_API_KEY
```
Create the databases (once):
```sql
CREATE DATABASE support_db CHARACTER SET utf8mb4;
CREATE DATABASE support_db_test CHARACTER SET utf8mb4;   -- used only by pytest
```
```bash
export FLASK_APP=wsgi.py          # Windows: set FLASK_APP=wsgi.py
flask db upgrade                  # apply migrations
python seed.py --reset            # 120 customers, 7 employees, 350 tickets (synthetic)
python wsgi.py                    # API on http://127.0.0.1:5000

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

### Environment variables (`backend/.env`; template in `.env.example`)
| Variable | Purpose |
|---|---|
| `DB_HOST` `DB_PORT` `DB_NAME` `DB_USER` `DB_PASSWORD` | MySQL connection |
| `TEST_DB_NAME` | Database used by pytest (must end in `_test`; tests refuse otherwise) |
| `SECRET_KEY` | JWT signing key (required) |
| `JWT_EXPIRES_MINUTES` | Session length (default 480) |
| `AI_PROVIDER` | `gemini` or `fake` (offline deterministic provider for demos/tests) |
| `AI_API_KEY` | Gemini API key |
| `AI_MODEL` | Default `gemini-3.5-flash-lite` (check the models your key can access) |
| `CORS_ORIGINS` | Allowed browser origins |
| `VITE_API_BASE_URL` | Frontend → API base URL (default `http://localhost:5000/api`) |

## Demo logins (synthetic data; password `Demo@12345`, override with `SEED_DEMO_PASSWORD`)
| Role | Email |
|---|---|
| Admin | `admin@supportdesk.example` |
| Manager | `manager1@supportdesk.example`, `manager2@…` |
| Agent | `agent1@supportdesk.example` … `agent4@…` |

## Demo script
1. **Urgent complaint**: Support Requests → *New request* → customer 102 → paste: *"My account has been accessed by someone else. I received a login notification from an unknown location and I can no longer access my account."* → *Preview AI analysis* → Critical / Security with reasoning and suggested action → create → on the ticket page a manager can approve or override the priority (reason recorded).
2. **AI assistant**: *Which requests are urgent right now?*, answer lists real Critical/High open tickets with IDs and statuses.
3. **Customer history**: *What are the unresolved problems for customer ID 102?*
4. **Tracking**: Dashboard → overdue list → open ticket → assign → update status → add note → check history and dashboard counts.

## Tests
```bash
cd backend && .venv\Scripts\python -m pytest          # needs MySQL + support_db_test (AI is mocked)
cd frontend && npm test                                # Vitest + RTL
cd frontend && npm run typecheck && npm run lint && npm run build
cd frontend && npx playwright install chromium && npx playwright test   # needs backend running + seeded DB (+ AI key for live Gemini)
```
See `docs/TESTING.md` for what was executed.

## Troubleshooting
- **`SECRET_KEY is not set`**: create `backend/.env` from `.env.example`.
- **`Access denied` / cannot connect**: check `DB_*`; user needs rights on `support_db` and `support_db_test`.
- **Chat says AI unavailable**: check `AI_API_KEY` and that `AI_MODEL` is available to your key (404 in backend log = retired model). The rest of the app keeps working.
- **Login 429**: login is limited to 10/min per IP.
- **Port in use**: backend 5000, frontend 5173.
