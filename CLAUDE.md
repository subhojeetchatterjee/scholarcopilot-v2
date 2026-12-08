# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Backend (run from repo root, venv at `.venv`):

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn app.main:app --reload --app-dir backend --port 8000
PYTHONPATH=backend python -m unittest discover -s backend/tests
PYTHONPATH=backend python -m unittest backend.tests.test_auth        # one module
PYTHONPATH=backend python -m unittest tests.test_auth.<Class>.<test> # one test (from backend/ on path)
```

Frontend (from `frontend/`): `npm run dev`, `npm run build`, `npm run lint`. There is no frontend test suite.

After installing dependencies, run both local servers from the project root with `./start.sh`; stop only the servers managed by these scripts with `./stop.sh`. Logs and PID state are kept in the ignored `.server-state/` folder.

Env: root `.env` (backend; see `.env.example`) and `frontend/.env.local` (`NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, optional `NEXT_PUBLIC_API_URL`). The DB schema is applied manually from `supabase/migrations/` via the Supabase SQL Editor. `README.md` has full Supabase/Google OAuth setup.

For a fresh Supabase database, apply `202612060001_private_scholarship_searches.sql`. For an existing database with the original schema, apply `202612060002_allow_multiple_searches.sql` to remove the previous per-user uniqueness constraint. Keep the per-user RLS policy enabled.

Access is invite-only in three layers, all keyed on `public.allowed_signup_emails` (populate it from the SQL Editor; never commit real emails): `202612080002_access_gate.sql` adds the `before_user_created_allowlist` Auth Hook (must be enabled under Authentication → Hooks → Before User Created) that rejects unapproved signups; `middleware.ts` signs out any session whose email has no row in that table (RLS exposes only the user's own row) and redirects to `/signin?error=not_approved`; and the backend rejects scans from emails outside the comma-separated `ALLOWED_EMAILS` env var (unset = any verified Google user). Approved users must be in both the table and `ALLOWED_EMAILS`. Do not rely on Google OAuth Testing mode, and note that triggers on `auth.users` did not block Google signups.

## Architecture

Next.js frontend (`frontend/`) + FastAPI backend (`backend/app/`) + Supabase (Google-only auth, Postgres with RLS).

**Scan flow** (`backend/app/main.py`): `POST /scan` → `require_google_user` (`auth.py`) validates the bearer token against Supabase `/auth/v1/user` and requires a Google identity with confirmed email → `reserve_search` (`search_store.py`) inserts a new history row *before* each scan's agent work → response streams SSE (`status`, `result`, `error` events) from `_stream_scan`, which runs `_run_agents` as a background task and drains a progress queue fed thread-safely from the search tool.

**Agents** (`agents.py`, Google ADK with `AnthropicLlm`, model via `SCHOLARCOPILOT_AGENT_MODEL`): three sequential agents sharing one in-memory ADK session per scan:
1. Scavenger — calls the `search_scholarships` tool (`web_search.py`: Tavily search + Jina Reader extraction). The tool writes results into a side-channel `source_payload` dict, so `main.py` reads sources from there rather than from the LLM's text output. Sources are picked round-robin across queries (max 8) so every query contributes; Jina pages that come back as 404/410 are dropped, and other error/block pages fall back to the Tavily snippet.
2. Auditor — gets the raw source payload (treated as untrusted text), checks deadlines via `check_deadline`, flags fees; output parsed into `AuditOutput`.
3. Matchmaker — scores audited results against the profile; output parsed into `MatchOutput`.

Agent outputs are JSON text validated through `parse_agent_json` into Pydantic models in `models.py`; optional Markdown JSON fences are stripped before parsing. If the Auditor finds no verified scholarships, skip the Matchmaker call and return an empty result without an unnecessary model request. Auditor warnings should be brief user-facing caveats, not source-by-source analysis. Malformed output fails the scan without an automatic model retry, avoiding unrequested additional API charges. The final `ScanResult` is saved with `complete_search` and sent as the `result` event. Failure or client cancellation calls `fail_search`; each search remains in the user's dashboard history. There is no per-user scan limit.

**Frontend**: App Router pages (`signin`, `signup`, `dashboard`, `auth/callback`), `middleware.ts` for Supabase session handling, `lib/supabase/` for clients and generated-style DB types (keep `database.types.ts` in sync with the migration). The SSE stream is consumed in `app/page.tsx`. The dashboard loads all of the signed-in user's searches newest-first. `ThemeToggle` persists the selected theme in local storage; `app/layout.tsx` applies it before hydration and suppresses the expected root-attribute mismatch. The service-role key must stay backend-only.
