# Known limitations and future improvements

## Known limitations
- **Security**: bearer JWT in `sessionStorage` is readable by any XSS (mitigated by React escaping; no CSP configured). Rate limits use in-memory storage (per process, reset on restart); use Redis in production. No password complexity policy beyond length ≥ 8, no account lockout/MFA. HTTPS/reverse-proxy not configured. Seed demo password is public.
- **AI**: analysis runs synchronously during ticket creation (adds LLM latency). Gemini model availability changes (the originally planned `gemini-2.5-flash` was retired for new keys during this build). LLM answers are summaries of tool output and can still be imperfectly worded; truncation to ≤25 rows is disclosed in the data, but the model may phrase it loosely. Chat history is client-side only. No confidence score is shown because none is calibrated.
- **Seed data**: tickets are generated from templates with rule-based analysis (they show “Rule-based (AI unavailable)”); only tickets created through the app get Gemini analyses.
- **Agent scope**: agents see assigned + unassigned tickets only; customer pages show counts limited to what they may see. Customers themselves (name/email/phone) are visible to all employees.
- **Frontend**: single ~826 kB JS bundle (no code splitting); status filter shows “All” when a comma list such as `Resolved,Closed` comes from a dashboard shortcut; no dark mode; no real-time updates (manual refresh/navigation).
- **Data**: SLA is wall-clock hours (no business hours/holidays); priority change recomputes `due_at` from creation time.
- **Not load-tested.**

## Future improvements
Async AI via a queue (see ARCHITECTURE.md), business-hours SLA, email/Slack alerts for overdue and critical tickets, duplicate/outage clustering by semantic similarity, evaluation set to measure AI priority accuracy and calibrate any confidence value, refresh tokens + HttpOnly cookies with CSRF, streaming chat answers, route-level code splitting, CI pipeline.
