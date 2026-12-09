# IdeaLoop AI (InnovateX 2026)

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
