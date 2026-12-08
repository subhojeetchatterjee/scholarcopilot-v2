# ScholarCopilot v2

ScholarCopilot v2 is an event-driven scholarship discovery starter: a Next.js
profile form streams progress from a FastAPI service while three Google ADK
agents powered by Claude search, audit, and match current scholarship opportunities.

## Architecture

- `frontend/` — Next.js and TypeScript user interface with an SSE client.
- `backend/` — FastAPI orchestration endpoint and Google ADK agents.
- Claude powers the agents through the Anthropic API. Tavily's Search API finds
  candidate pages, and Jina Reader extracts their content as LLM-friendly text.
- Supabase Auth provides Google OAuth, and Supabase Postgres stores private
  search history. Row-level security lets each signed-in user read only their
  own saved profiles and results.
- The Auditor checks deadlines against the current date, flags application fees,
  and produces validated structured output. The Matchmaker scores each audited
  result against the submitted profile.

The backend keeps agent session state in ADK's in-memory session service for
one scan. The submitted profile and final result are saved in Supabase; raw
webpage text is not stored.

The scholarship portal (`/`) and dashboard require a confirmed Google session.
Signed-out visitors are redirected to sign-in, and the backend independently
rejects scan requests without a verified Google bearer token.

## Run locally

1. Create a Supabase project, enable Google under **Authentication → Providers**,
   and disable email/password sign-up so Google is the only identity provider.
   In Google Cloud, add the Supabase callback URL
   `https://<project-ref>.supabase.co/auth/v1/callback` to the OAuth client's
   authorized redirect URIs. In Supabase's URL configuration, set the site URL
   to `http://localhost:3000` and allow `http://localhost:3000/auth/callback`.
2. For a new database, apply
   `supabase/migrations/202612060001_private_scholarship_searches.sql` in the
   Supabase SQL Editor. For an existing database that already has this schema,
   apply `supabase/migrations/202612060002_allow_multiple_searches.sql` to
   remove the previous per-user uniqueness constraint.
3. Copy `.env.example` to `.env` and set `CLAUDE_API_KEY`, `TAVILY_API_KEY`,
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY`.
   Create a Claude API key in the
   [Anthropic Console](https://console.anthropic.com/settings/keys) and a
   Tavily API key at [app.tavily.com](https://app.tavily.com/).
   `JINA_API_KEY` is optional; it increases Jina Reader's rate limits. Get one
   from the [Jina Reader page](https://jina.ai/reader/). Keep the Supabase
   service-role key secret and server-side; never add it to frontend variables.
4. Copy `frontend/.env.local.example` to `frontend/.env.local` and set
   `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` to the same
   Supabase project values. Set `NEXT_PUBLIC_API_URL` if the backend is hosted
   somewhere other than `http://localhost:8000`.
5. Install the backend:

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r backend/requirements.txt
   ```

6. Install frontend dependencies:

   ```sh
   cd frontend
   npm install
   ```

7. From the project root, start or stop both local servers with:

   ```sh
   ./start.sh
   ./stop.sh
   ```

   The scripts keep PID files and logs in the ignored `.server-state/` folder.
   The frontend runs at <http://localhost:3000> and the API at
   <http://localhost:8000>. Configure `BACKEND_CORS_ORIGINS` to a
   comma-separated list of permitted browser origins in `.env`.

## Deploy

The frontend and API are separate services: deploy `frontend/` to Vercel and
the FastAPI service to Render using the root `render.yaml` Blueprint. Push this
project to a GitHub repository first; both providers deploy from that repository.

1. In Render, create a new Blueprint from the repository. Set the prompted
   environment variables `CLAUDE_API_KEY`, `TAVILY_API_KEY`, `JINA_API_KEY`,
   `SCHOLARCOPILOT_AGENT_MODEL`, `SUPABASE_URL`,
   `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and
   `BACKEND_CORS_ORIGINS`. The blueprint uses Render's free Singapore service
   and exposes `/health` as its health check. Free instances spin down after
   15 minutes without traffic, so expect a cold start of about a minute; upgrade
   the service plan if that availability is not acceptable. Keep all API and
   service-role keys in Render's environment settings, never in the repository.
2. In Vercel, import the same repository and set **Root Directory** to
   `frontend`. Add these Production environment variables before deploying:
   `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and
   `NEXT_PUBLIC_API_URL` (the Render service's HTTPS URL, without a trailing
   slash).
3. Add the final Vercel production URL to Render's `BACKEND_CORS_ORIGINS`
   (for example, `https://your-project.vercel.app`) and redeploy the API.
4. In Supabase **Authentication → URL Configuration**, set the Site URL to the
   production Vercel URL and allow `https://your-project.vercel.app/auth/callback`
   as a redirect URL. In Google Cloud, keep the Supabase callback URL
   `https://<project-ref>.supabase.co/auth/v1/callback` as the OAuth client's
   authorized redirect URI. Keep Google OAuth in Testing and add only approved
   accounts as test users.
5. Restrict access: run `supabase/migrations/202612080002_access_gate.sql` in
   the Supabase SQL Editor, then enable it under **Authentication → Hooks →
   Before User Created** (Postgres function `before_user_created_allowlist`).
   Approve accounts with
   `insert into public.allowed_signup_emails (email) values ('you@gmail.com');`
   and set `ALLOWED_EMAILS` on Render to the same comma-separated emails.
   Unapproved accounts cannot sign up, are signed out by the web app, and cannot
   run scans.
6. Test sign-in, a complete scan, and the dashboard on the production URL.

New users create their account through the Google sign-up flow; only Google
identities with a confirmed email are accepted. Authenticated users can start
multiple scans; each scan is saved as a separate dashboard history entry before
agent work begins, including searches that later fail or are cancelled. Scans
are uncapped, so restrict Google OAuth test users to people you approve and
monitor third-party API usage.

Run the backend contract tests from the project root with:

```sh
PYTHONPATH=backend python -m unittest discover -s backend/tests
```

## SSE events

`POST /scan` accepts a JSON student profile and returns `text/event-stream`.
Named events are `status` (agent activity), `result` (validated matches and
audit counts), and `error` (a surfaced scan failure). `GET /health` is a
lightweight service check.

The results are research leads, not award guarantees. Always confirm eligibility,
deadlines, and application requirements with the original scholarship provider.
