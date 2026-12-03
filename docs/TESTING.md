# Testing summary

Executed on 2026-12-03 (Windows 11, Python 3.12, Node 24, MySQL 8.0.46).

| Suite | Command | Result |
|---|---|---|
| Backend (pytest, real MySQL `support_db_test`, AI mocked via `FakeProvider`) | `python -m pytest` | **145 passed, 0 failed** |
| Frontend (Vitest + RTL, services mocked) | `npm test` | **56 passed, 0 failed** |
| End-to-end (Playwright, Chromium, real React + Flask + MySQL + live Gemini) | `npx playwright test` | **1 passed**: the 12-step journey |
| Type check / lint / build | `tsc -b`, `eslint src`, `ruff check`, `vite build` | clean / clean / clean / succeeds |

What the backend tests cover: DB connection, login (valid, invalid, inactive, case-insensitive, audit), hashing, token revocation/tampering, role matrix, ticket create/list/filter/sort/search/pagination, status/priority/assign/escalate/comment/edit, history, AI-vs-approved priority separation, SLA configuration, customer history, dashboard numbers and their reaction to changes, Pydantic validation of AI output, rules, hybrid prioritiser, provider failure fallback, tool allowlist, argument validation (including SQL-injection-shaped input), result caps, no sensitive fields in tool output, agent visibility inside tools and chat, forbidden-tool containment, employee admin, audit logs.

The e2e test verifies persistence by reading MySQL directly (not through the API): the new ticket row, its AI analysis row, history event order, the dashboard total, and that every ticket the assistant cites is an open Critical ticket in the database.

Live Gemini was exercised manually via curl (analysis of the Demo 1 complaint → Critical/Security with reasoning; chat tool-calling for Demo 2 and Demo 3) and inside the e2e run. Automated pytest never calls Gemini.

Not executed / gaps
- No load or performance testing; "thousands of tickets" is a design intent (indexes, server pagination), not a measured claim.
- Rate limiting (login 10/min, AI 20/min) is configured but disabled in tests, and has not been exercised by an automated test.
- Responsive layout was checked by screenshots at 1440 px and 390 px only for dashboard (and desktop ticket page); not all pages/breakpoints, no automated visual tests, no accessibility audit tool run.
- Only Chromium was used for e2e.
