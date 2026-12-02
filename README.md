# SCAR — Self-Correcting Agent for Research

An autonomous research agent. You ask a question; it searches the web, extracts
atomic claims, fuses them into a knowledge graph, detects contradictions, decides
whether another iteration is worth the money, and writes an evidence-backed report.
The whole investigation streams to the UI live and stays replayable afterwards.

**Status:** V1 and V2 are complete — see [docs/STATUS.md](docs/STATUS.md) for the
per-phase record and the remaining polish list.

## How it works

```
question
   │
   ▼
Search ──► Extract claims ──► Fuse (IKF) ──► Detect contradictions / gaps
   ▲                                                    │
   └──────────── JEV decides next action ◄──────────────┘
                              │
                              ▼
                     Evidence-backed report
```

- **JEV** (`services/decision_engine.py`) is the live policy: `SEARCH`, `VERIFY`,
  `EXPAND_QUERY`, `STOP`, with plateau, coverage and budget stop rules.
- **IKF 2.0** (`services/ikf/`) resolves entities, separates temporal versions from
  real conflicts, scores evidence strength and records provenance.
- **Long-term memory** (`services/memory/`) carries claims, sources and strategies
  across sessions.
- **Offline RL** (`services/rl/`) records every transition and learns a shadow policy;
  JEV still makes every live decision.
- **Adaptive router** (`services/model_router.py`) routes across Ollama → Gemini →
  Groq, with cooldowns, budgets and per-session telemetry.

## Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, SQLAlchemy 2 async, Pydantic 2, Alembic |
| Database | SQLite for local development, PostgreSQL for deployment |
| Realtime | WebSocket + durable `session_events` replay log |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, hand-written CSS tokens |
| Graph | vis-network |
| Tests | pytest (backend), `node --test` (frontend) |

## Quickstart

Prerequisites: Python 3.11, Node 24, and free API keys for Tavily, Google AI Studio
(Gemini) and Groq. Ollama is optional.

```bash
# 1. Environment
cp .env.example backend/.env        # then fill in TAVILY/GEMINI/GROQ keys

# 2. Backend
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt -r backend/requirements-dev.txt   # Windows
# .venv/bin/pip install ...                                                            # macOS/Linux
cd backend
../.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 3. Frontend (separate terminal)
cd frontend
npm ci
npm run dev
```

Open <http://127.0.0.1:3000>. The backend health probe is
<http://127.0.0.1:8000/health> and the OpenAPI UI is at `/docs`.

In development the backend accepts the shipped key
`dev_api_key_jev_ikf_2026`; any other environment requires `API_KEY` to match
exactly, including the WebSocket `api_key` query parameter.

`frontend/.env.local` (optional locally, required when deployed):

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
NEXT_PUBLIC_API_KEY=dev_api_key_jev_ikf_2026
```

## Tests and gates

```bash
# Backend, from backend/
../.venv/Scripts/python.exe -m pytest -q      # 336 tests
../.venv/Scripts/python.exe -m ruff check app tests
../.venv/Scripts/python.exe -m mypy app

# From the repository root, the same suite
pytest -q

# Frontend, from frontend/
npx tsc --noEmit
npm run lint
npm test                                       # 16 tests
npm run build
```

`alembic upgrade head` plus `alembic check` in `backend/` must stay clean: migrations
and models define the same schema, and CI enforces it.

## Repository layout

```
backend/
  app/api/           routes, middleware, errors, rate limiting
  app/database/      models, repositories, Alembic migrations
  app/services/      orchestrator, JEV, IKF, memory, RL, reports
  app/integrations/  search and LLM providers
  tests/             pytest suite
frontend/
  app/               layout, landing page, console page, CSS tokens
  components/        landing, research, panels, layout, ui
  lib/               API client, socket hook, timeline, PDF export
docs/                documentation (start at docs/README.md)
```

## Documentation

| Document | What it is |
|---|---|
| [docs/STATUS.md](docs/STATUS.md) | Current status, completed phases, what is left |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Free deployment walkthrough |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System architecture |
| [docs/REFERENCE.md](docs/REFERENCE.md) | Code-level reference of the delivered system |
| [docs/DESIGN.md](docs/DESIGN.md) | Design system and colour tokens |
| [docs/ENGINEERING-RULES.md](docs/ENGINEERING-RULES.md) | Engineering conventions |
| [docs/product/PRD.md](docs/product/PRD.md) | Original product brief |
| [docs/product/PHASES.md](docs/product/PHASES.md) | Original five-phase delivery plan |
| [docs/history/](docs/history/) | Dated plans, lessons and older onboarding notes |

`.planning/` is a local, git-ignored working record and is not part of the
published documentation.
