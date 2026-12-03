# Smart Customer Support Intelligence Platform

## 1. Project Overview

The **Smart Customer Support Intelligence Platform** is an AI-powered customer support management system designed to help organisations manage, analyse, and prioritise large volumes of customer complaints and service requests.

When companies receive thousands of customer requests, support teams often struggle to identify urgent issues, monitor unresolved tickets, track customer history, and respond within defined Service Level Agreements (SLAs).

Our platform addresses these challenges by combining centralised ticket management, AI-assisted analysis, predictive SLA monitoring, and duplicate complaint detection into one system.

The primary goal is to help support teams move from reactive complaint handling to proactive and data-driven customer support.

## 2. Problem Statement

Large organisations receive customer complaints through multiple channels and may face challenges such as:

- Difficulty identifying urgent complaints among large volumes of requests.
- Delays in resolving high-priority issues.
- Poor visibility into unresolved and overdue tickets.
- Limited access to complete customer complaint history.
- Repeated complaints about the same or related issues.
- Difficulty monitoring employee workloads and support performance.
- Lack of meaningful insights from customer feedback.

Traditional ticket management systems mainly focus on storing and tracking requests. Our approach adds an intelligence layer to help employees make better decisions.

## 3. Our Approach

We designed the platform around three main principles.

### 3.1 Centralised Complaint Management

All customer complaints are maintained in a centralised system.

Employees can create, view, update, assign, and track tickets. Managers can monitor overall support performance through dashboards and analytics.

Each ticket maintains its status, priority, assigned employee, customer details, timestamps, and complaint history.

### 3.2 AI-Assisted Decision Making

AI is used to analyse complaint information and assist employees in understanding customer issues.

The system can:

- Classify complaints into relevant categories.
- Analyse customer sentiment.
- Identify complaint severity and urgency.
- Recommend a ticket priority.
- Provide reasoning behind its recommendations.
- Answer questions about actual ticket and customer information through controlled backend tools.

AI recommendations are intended to support human decisions, not replace them. Employees retain control over final ticket priorities and decisions.

### 3.3 Proactive Monitoring

Instead of waiting until a ticket becomes overdue, the platform aims to identify potential problems earlier.

Two important capabilities support this approach:

- Predictive SLA monitoring.
- Duplicate and related complaint detection.

These capabilities help support teams identify risks and recurring problems before they become larger operational issues.

## 4. Main Features

### 4.1 Dashboard and Analytics

- Overview of total, open, pending, resolved, and overdue tickets.
- Ticket distribution by category and priority.
- Employee workload visibility.
- Complaint trends and performance insights.
- Visual analytics using charts and graphs.

### 4.2 Customer Management

- Customer profile management.
- Customer information and contact details.
- Complete complaint history.
- Access to previous interactions and ticket records.

### 4.3 Employee Management

- Employee profile management.
- Ticket assignment and workload visibility.
- Role-based access permissions.
- Manager and employee views.

### 4.4 Ticket Management

- Create and update customer complaints.
- Assign tickets to employees.
- Track ticket status throughout its lifecycle.
- Set priorities and deadlines.
- Search, filter, sort, and paginate tickets.
- Maintain ticket activity and history.

### 4.5 AI Complaint Analysis

The system uses Claude to analyse customer complaints and return structured information, including:

- Complaint category.
- Customer sentiment.
- Severity and urgency.
- Recommended ticket priority.
- Reasoning behind the recommendation.
- Suggested next action.

The output is validated before being used by the application.

Employees can review recommendations and make their own decisions.

### 4.6 AI-Powered Support Assistant

The platform includes a conversational assistant that helps employees retrieve information from the system using natural-language questions.

Example questions:

- How many complaints are currently unresolved?
- Show me all high-priority tickets.
- Which tickets are overdue?
- Show the complaint history of a particular customer.
- What are the most common complaint categories?

The assistant uses approved backend functions to retrieve information from MySQL. It does not receive unrestricted database access or independently invent ticket records.

### 4.7 Predictive SLA Monitoring

This feature identifies tickets that may be at risk of missing their SLA deadlines.

The initial implementation uses an explainable rule-based risk-scoring approach rather than claiming to use a trained machine-learning prediction model.

The risk assessment considers factors such as:

- Time remaining before the deadline.
- Ticket priority.
- Current ticket status.
- Time already spent unresolved.
- Assigned employee workload.
- Historical resolution information, where available.

Each ticket receives a risk score and a corresponding risk level.

The system highlights high-risk tickets so employees and managers can take action before an SLA is breached.

Response and resolution deadlines are tracked separately where applicable.

### 4.8 Duplicate and Related Complaint Detection

Customers may submit multiple complaints about the same issue or problems with similar underlying causes.

To identify these patterns, the platform uses semantic similarity.

The process involves:

1. Converting complaint descriptions into numerical embeddings using Sentence Transformers.
2. Comparing these embeddings against existing complaint embeddings.
3. Using FAISS to retrieve similar complaints efficiently.
4. Identifying potential duplicates and related complaints.
5. Presenting the results for employee review.

The system distinguishes between potential duplicates and related complaints. Similarity alone does not prove that two complaints are identical.

Employees review the results before confirming or rejecting a duplicate relationship. Complaints are never automatically merged.

## 5. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React + Vite | User interface |
| Styling | Tailwind CSS | Responsive UI styling |
| Routing | React Router | Frontend navigation |
| Charts | Recharts | Dashboard visualisations |
| Icons | Lucide React | Interface icons |
| API communication | Axios | Frontend-backend communication |
| Backend | Python + Flask | REST API and business logic |
| Database | MySQL | Persistent application data |
| ORM | SQLAlchemy | Database operations |
| Database driver | PyMySQL | MySQL connectivity |
| AI provider | Anthropic Claude API | Complaint analysis and conversational assistant |
| Validation | Pydantic | Structured data validation |
| Embeddings | Sentence Transformers | Semantic complaint representation |
| Similarity search | FAISS | Similar complaint retrieval |
| Backend testing | Pytest | Backend testing |
| Frontend testing | Vitest + React Testing Library | Frontend testing |
| API testing | Postman | API verification |
| Version control | Git + GitHub | Source code management |

## 6. System Architecture

The application follows a layered architecture in which the frontend, backend, database, and AI services have separate responsibilities.

### Architecture Flow

```text
             USER
               |
               v
       REACT FRONTEND
        (Vite + Tailwind)
               |
               v
        FLASK REST API
               |
       +-------+--------+
       |       |        |
       v       v        v
   BUSINESS   AUTH    VALIDATION
    LOGIC     & RBAC
       |
       +-------------------------+
       |            |            |
       v            v            v
     MySQL       CLAUDE API   AI SERVICES
   DATABASE                   |
       |                      +-- Sentence Transformers
       |                      |
       |                      +-- FAISS
       |
       v
  TICKETS, CUSTOMERS,
  EMPLOYEES, HISTORY,
  SLA AND RELATIONSHIPS
```

### Component Responsibilities

**Frontend**

Handles user interaction, dashboards, forms, ticket management, analytics, and communication with backend APIs.

**Backend**

Manages authentication, role-based permissions, validation, application logic, ticket operations, AI orchestration, and database communication.

**MySQL Database**

Stores structured application information, including customers, employees, tickets, ticket history, SLA information, and complaint relationships.

**Claude API**

Processes complaint descriptions, generates structured analysis, and assists with natural-language queries using controlled tool calling.

**Sentence Transformers and FAISS**

Support semantic similarity searches for identifying potentially duplicate and related complaints.

## 7. Main Design Decisions and Trade-offs

Our design focuses on reliability, explainability, maintainability, and practical implementation.

| Design decision | Benefit | Trade-off |
|---|---|---|
| Layered architecture | Separates responsibilities and simplifies maintenance | Requires clear coordination between layers |
| AI-assisted prioritisation | Helps employees understand complaint urgency | AI recommendations may occasionally be inaccurate |
| Rule-based SLA risk scoring | Transparent and easy to explain | Less adaptive than a properly trained predictive model |
| Semantic similarity detection | Identifies related complaints beyond exact keyword matches | Similarity scores require careful interpretation |
| Controlled AI tool calling | Protects database access and improves factual reliability | Requires predefined backend tools |
| Human approval of AI suggestions | Keeps employees in control | Requires human review |
| Pagination and database indexing | Supports larger ticket volumes and faster queries | Indexes require maintenance and can add write overhead |

### Data Management and Performance

To support larger datasets, we plan the application around the following practices:

- Server-side pagination instead of loading every ticket at once.
- Server-side filtering and sorting.
- Database indexes for frequently queried fields.
- Bounded result sets for AI assistant queries.
- Efficient retrieval of customer and ticket history.
- Consistent sorting to prevent records from being skipped between pages.

These practices help the system remain responsive as the number of customers and tickets increases.

## 8. Security and Reliability

Security and reliability are important because the platform handles customer information.

Our approach includes:

- Secure password hashing.
- Role-based access control enforced by the backend.
- Environment variables for API keys and database credentials.
- Input validation for API requests.
- Parameterised database operations.
- Restricted AI tool permissions.
- Controlled access to customer information.
- Error handling for failed AI requests.
- Audit history for important ticket changes.

AI availability should not determine whether employees can create or manage tickets. If the AI service is unavailable, employees should still be able to use the core ticket management functionality and assign priorities manually.

AI-generated recommendations should also be stored separately from employee-approved decisions.

## 9. Testing Strategy

Testing is necessary to verify that the different components work together correctly.

Our testing approach includes:

**Backend testing**
- API endpoint testing.
- Authentication and authorisation testing.
- Ticket creation and update testing.
- Database operation testing.
- SLA risk-scoring logic testing.
- Complaint similarity detection testing.

**Frontend testing**
- Component rendering.
- Form validation.
- User interactions.
- Dashboard and ticket views.
- API loading and error states.

**Integration testing**
- Frontend and backend communication.
- Backend and MySQL integration.
- AI response validation.
- AI tool execution and permission checks.

**Performance testing**
- Pagination with larger datasets.
- Filtering and sorting performance.
- Database query efficiency.
- Similarity search performance.

AI provider calls should be mocked in automated tests to avoid unnecessary API costs and make test results reproducible.

## 10. Limitations and Assumptions

The current approach has some limitations:

- AI-generated classifications and recommendations may not always be correct.
- Rule-based SLA risk scoring is not equivalent to a trained predictive model.
- Semantic similarity can identify related complaints that are not actual duplicates.
- The quality of AI analysis depends on the clarity and completeness of complaint descriptions.
- FAISS similarity search requires appropriate index management and synchronisation with stored complaint records.
- Performance at very large scale needs to be validated through load testing.

For these reasons, the platform keeps employees involved in important decisions.

## 11. What We Would Do With More Time

Given additional development time and access to sufficient real-world data, we would focus on improving accuracy, scalability, and operational intelligence.

### 11.1 Improve SLA Prediction

We would collect historical ticket data, including resolution times, priority changes, workloads, and SLA outcomes.

This data could be used to train and evaluate a machine-learning model that predicts the probability of SLA breaches more accurately than fixed rules.

### 11.2 Improve Complaint Similarity Detection

We would evaluate different embedding models, tune similarity thresholds using labelled complaint data, and improve duplicate detection accuracy.

We would also introduce better feedback mechanisms using employee confirmations and rejections.

### 11.3 Improve Scalability

We would evaluate background job processing for expensive operations, caching for frequently accessed information, and more advanced pagination strategies.

We would also conduct load testing to identify database and API bottlenecks.

### 11.4 Improve AI Evaluation and Monitoring

We would create a structured evaluation dataset to measure:

- Complaint classification accuracy.
- Sentiment analysis quality.
- Priority recommendation accuracy.
- AI response reliability.
- Tool-calling correctness.

We would also monitor AI latency, failures, and usage costs.

### 11.5 Improve Operational Insights

We would further evaluate recurring complaint patterns and identify common underlying issues across complaint groups, helping managers understand where operational improvements may be needed.

## 12. Conclusion

The Smart Customer Support Intelligence Platform aims to improve how organisations manage customer complaints by combining centralised ticket management with AI-assisted decision-making and proactive monitoring.

Rather than simply storing customer requests, the platform helps support teams understand complaint urgency, identify potential SLA risks, discover repeated issues, and access relevant customer information.

Our approach prioritises explainability, employee control, data reliability, and scalability.

**The ultimate goal is to transform customer support from a reactive ticket-handling process into a more intelligent, proactive, and data-driven system.**

---

## 13. Setup and Running

### Folder structure
```
backend/  app/{models,schemas,routes,services,ai,utils}  migrations/  tests/  seed.py  scripts/  wsgi.py
frontend/ src/{components,pages,services,hooks,context,types,utils,__tests__,test}  e2e/
docs/     API.md SCHEMA.md ARCHITECTURE.md AI_WORKFLOW.md TESTING.md LIMITATIONS.md
```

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
python seed.py --reset            # synthetic customers, employees and tickets (wipes existing data)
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
| `AI_PROVIDER` | `anthropic`, `gemini`, or `fake` (offline deterministic provider for demos/tests) |
| `AI_API_KEY` | API key for the chosen provider (for `anthropic`, an Anthropic key starting `sk-ant-`) |
| `AI_MODEL` | Model name, e.g. `claude-sonnet-5-5` for Anthropic |
| `EMBEDDING_PROVIDER` `EMBEDDING_MODEL` | Local Sentence Transformers model for similarity (or `disabled`) |
| `CORS_ORIGINS` | Allowed browser origins |
| `VITE_API_BASE_URL` | Frontend to API base URL (default `http://localhost:5000/api`) |

Never commit `backend/.env`; it is git-ignored.

### Demo logins (synthetic data; password `Demo@12345`, override with `SEED_DEMO_PASSWORD`)
| Role | Email | Can do |
|---|---|---|
| Admin | `admin@supportdesk.example` | Everything, including SLA rules, settings, employees, audit log |
| Manager | `manager1@supportdesk.example`, `manager2@…` | All tickets, assign anyone, approve/override priority, escalate, SLA and similarity review |
| Agent | `agent1@supportdesk.example` … `agent4@…` | Own and unassigned tickets only; claim unassigned tickets ("Assign to me"), change status, add notes |

### Demo script
1. **Urgent complaint**: Support Requests → *New request* → customer 102 → paste: *"My account has been accessed by someone else. I received a login notification from an unknown location and I can no longer access my account."* → *Preview AI analysis* → Critical / Security with reasoning and suggested action → create → on the ticket page a manager can approve or override the priority (reason recorded).
2. **AI assistant**: *Which requests are urgent right now?*, answer lists real Critical/High open tickets with IDs and statuses.
3. **Customer history**: *What are the unresolved problems for customer ID 102?*
4. **Tracking**: Dashboard → overdue list → open ticket → assign → update status → add note → check history and dashboard counts.

### Tests
```bash
cd backend && .venv\Scripts\python -m pytest          # needs MySQL + support_db_test (AI is mocked)
cd frontend && npm test                                # Vitest + RTL
cd frontend && npm run typecheck && npm run lint && npm run build
cd frontend && npx playwright install chromium && npx playwright test   # needs backend running + seeded DB (+ AI key for live Claude)
```
See `docs/TESTING.md` for what was executed.

### Troubleshooting
- **`SECRET_KEY is not set`**: create `backend/.env` from `.env.example`.
- **`Access denied` / cannot connect**: check `DB_*`; user needs rights on `support_db` and `support_db_test`.
- **Chat says AI unavailable / AuthenticationError in backend log**: check that `AI_API_KEY` matches `AI_PROVIDER` and that `AI_MODEL` is available to your key. The rest of the app keeps working.
- **Settings page shows the wrong provider**: it reads the server config at startup; restart `python wsgi.py` after editing `.env`.
- **Login 429**: login is limited to 10/min per IP.
- **Port in use**: backend 5000, frontend 5173.
