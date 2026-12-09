# innovexa-platform
Innovexa – Enterprise Innovation Management Platform

_Formerly IdeaLoop AI._

AI-powered enterprise innovation platform: employees submit ideas, AI evaluates them,
managers review and decide, approved ideas are tracked to measurable impact.

## Layout
- `backend/` FastAPI + SQLModel modular monolith (one process, one database)
  - `app/` core: ideas, revisions, model-agnostic AI evaluation, review workflow, comments, history
  - `overlap/` duplicate & overlap detection, link/merge (mounted at `/api/overlap` when present)
  - `delivery/` implementation tracking & impact dashboard (mounted at `/api/delivery` when present)
- `frontend/` Next.js (App Router, TypeScript) + Tailwind + shadcn/ui
- `docs/` design notes

## Run it (Windows, PowerShell)

Backend (Python 3.10+):
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # add GEMINI_API_KEY (or another provider) when you have it
uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

Frontend (Node.js 22.12+, pinned in `frontend/.nvmrc`):
```powershell
node -v                     # v22.12 or newer
cd frontend
npm install
npm run dev
```
Open http://localhost:3000 and pick a person. All 20 people are fictional, with PRD v2.0 roles
(employee, reviewer, specialist, department head, leadership, implementation owner, admin).
See `docs/prd-v2.md` for who is who and the demo script.

Tests: `cd backend; pytest -q`

Without any API key the app uses the built-in offline rubric, so the demo always works.
The database is `backend/idealoop_v2.db` (the pre-PRD-v2 `idealoop.db` is left untouched and no longer used).
Delete `idealoop_v2.db` to reset the demo data. `SEED_MODE=demo` (default) puts some ideas in implementation so the
portfolio has data; `SEED_MODE=fresh` starts all 11 sample ideas as Submitted.

Sample ideas: IDEA-001..008 are the organizers' (internal improvements). IDEA-009..011 are our own fictional
business-growth ideas: a new product, an improvement to a client's product and an improvement to our own product.

## Hosting
To host it on Render (frontend, backend and Postgres from one Blueprint), see `docs/deploy-render.md`.

## AI providers (model-agnostic)
Every provider gets the same prompt and must return the same structured assessment
(`backend/app/evaluation/schema.py`); the weighted score is computed by the backend.

| Provider | Key | Model variable |
|---|---|---|
| Google Gemini | `GEMINI_API_KEY` | `GEMINI_MODEL` (default `gemini-3.8-flash`) |
| Anthropic Claude | `ANTHROPIC_API_KEY` | `ANTHROPIC_MODEL` (default `claude-opus-5-5`) |
| OpenAI or compatible (Azure, OpenRouter, Groq, Ollama, LM Studio) | `OPENAI_API_KEY` (+ `OPENAI_BASE_URL`) | `OPENAI_MODEL` |
| Offline rubric | none | none |

Every prompt also carries the admin-editable **company profile** (what the company does, client domains,
products, clients and markets, strategic priorities, constraints). Each assessment records the profile version it used.

`LLM_PROVIDER` picks the default (`auto` = first one with a key). Admins can change the
default under **Admin settings** and pick any provider/model per evaluation with **Re-evaluate**;
earlier runs are kept for comparison. If a live provider fails, the offline rubric is used
and the result says so.

## Runtime safety settings (backend/.env)

| Variable | Default | Meaning |
|---|---|---|
| `DEMO_MODE` | `true` | Keeps the demo identity picker (X-User-Id header). This is **not** authentication; a banner says so in the app. With `false`, the user list needs a signed-in caller. |
| `AI_TIMEOUT_SECONDS` | `60` | Time limit for one live AI provider call. |
| `AI_MAX_RETRIES` | `2` | Retries for a failed live AI call before falling back or failing. |
| `AI_STALE_PENDING_MINUTES` | `10` | On startup, AI evaluations still pending after this long (e.g. after a restart) are marked failed so they can be retried. |

The database file name stays `idealoop_v2.db` so existing local data keeps working.

## Database migrations (Alembic)

The backend applies schema migrations on startup (`backend/app/migrate.py`, scripts in `backend/migrations/`).
- A database made before migrations existed is checked against the baseline and stamped; no data changes. If it does not match, startup stops and lists the differences.
- Before applying a migration to a SQLite file, the backend copies it to `<file>.bak-<UTC time>`. To roll back: stop the backend and copy the backup over the database file.
- On PostgreSQL, pending migrations stop startup unless `DB_AUTO_MIGRATE=true`; take a `pg_dump` first, or run `alembic upgrade head` yourself.
- Needs the new dependency `alembic` (`pip install -r backend/requirements.txt`).

## Tenancy (multi-company)

Every business table has `tenant_id`; isolation is enforced on the server for every query and write (`backend/app/tenancy.py`), covered by `backend/tests/test_tenancy.py`.
- Existing databases are upgraded by migration `0002_tenancy`: all existing rows go to the demo tenant `t-corvanta` (fictional Corvanta data). A backup is written first.
- A new (non-demo) tenant starts with an empty company profile and an approval policy marked UNCONFIRMED; nothing about a real company is invented.
- Idea ids (IDEA-###) stay unique across all tenants.

## Sign-in (pilot authentication)

- Real users sign in with email + password. Sessions are server-side; the browser holds only an HttpOnly cookie. Passwords are hashed with scrypt (standard library, no extra dependency).
- `DEMO_MODE=true` additionally shows the demo identity picker, but only for demo tenants and only for identities without a password. Set `DEMO_MODE=false` for a pilot with real people.
- Settings: `SESSION_HOURS` (12), `COOKIE_SECURE` (set `true` behind HTTPS), `LOGIN_MAX_FAILURES` (5), `LOGIN_LOCK_MINUTES` (15), `PASSWORD_MIN_LENGTH` (12).
- Until the onboarding screens exist, set up a pilot company from the backend folder:
  ```
  python -m app.cli create-tenant --id t-yourco --name "Your company"
  python -m app.cli create-user --tenant t-yourco --id u-admin --name "Admin Name" --email admin@yourco.example --department "IT Admin" --roles ADM
  python -m app.cli set-password --email admin@yourco.example
  ```
- This is pilot-grade sign-in, not SSO. There is no self-service password reset or MFA yet.

## Company onboarding (Admin settings)

- **Setup** tab: checklist and an explicit **Launch workspace** button. A tenant created with `create-tenant` starts *pending setup*: only its administrators can sign in until launch. Launch needs the company profile and approval policy saved by an administrator (starting values are examples, never confirmations), at least one approver (Department head or Leadership) and one Reviewer.
- **People** tab: invite people (a one-time link, valid `INVITE_DAYS`=7 days, that you send yourself; Innovexa does not send email yet), change departments and roles, suspend or reactivate. Nobody is deleted; suspension signs the person out everywhere. You cannot remove the last administrator or suspend yourself.
- Invited people open `/accept?token=...`, choose a password and are signed in.
- Since built: per-company departments, AI-assisted summaries of uploaded documents, and the platform console (`/platform`) where the Innovexa platform admin creates companies and their first administrator.
- Not built yet: self-service company registration (needs email verification), bulk import, outbound email.

## Analytics (KPIs)

KPIs follow the Analytics specification as documented (decision 9 Dec 2026): pipeline, decision turnaround, approval rate, implementation rate, owner coverage and verified impact. Each tile states its cohort with numerator and denominator. Targets stay **provisional** until a department head or leadership approver (not the owner) approves them. The data-quality view lists missing owners and baselines, provisional targets, overdue milestones and verifications; the overdue threshold `VERIFY_OVERDUE_DAYS` (14) is provisional. Real tenants show "Live data"; only the demo tenant is labelled simulated.

## Production-style run (what the pilot PC uses)

```powershell
# backend (keeps the API on localhost only)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# frontend (Next proxies /api to the backend, so leave NEXT_PUBLIC_API_URL empty in frontend/.env.local)
cd frontend
npm run build
npx next start -H 0.0.0.0 -p 3000
```
Rebuild the frontend (`npm run build`) after every update.

## Deployment prerequisites and secrets

- Python 3.10+ (tested on 3.13) and Node.js 22.12+.
- `backend/.env` (copy from `.env.example`). Never commit it.
- `SECRET_KEY`: encrypts company AI keys stored in the database. If unset, the backend creates `backend/.secret_key`; keep that file (or the env value) safe and backed up, or stored keys cannot be read. Never commit it.
- `UPLOAD_DIR` (default `backend/uploads/`): idea and company attachments. Back it up with the database.
- Set `DEMO_MODE=false` and `COOKIE_SECURE=true` behind HTTPS for a real pilot.
- Not in this repository on purpose: `.env` files, `.secret_key`, databases (`*.db`), backups, uploads, `node_modules`, `.next`, virtual environments.

## Tests

- Backend: `cd backend; pytest -q`
- Frontend: `cd frontend; npx tsc --noEmit; npm run lint; npm run build` (there are no frontend unit tests yet)
- End-to-end smoke test (Playwright, needs both servers running with `DEMO_MODE=true`): `python e2e/smoke.py`
