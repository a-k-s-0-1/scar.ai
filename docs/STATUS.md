# Project Status

**As of 2026-12-02.** This is the canonical status document. It records what is
implemented, what was measured, and what remains. Planning artifacts in
`docs/product/` describe the original intent, not the current state.

## Answer first

- **V1 is complete.** All five planned phases are implemented and covered by tests.
- **V2 is complete.** All six workstreams (2.1–2.6) are shipped.
- **No planned phase is outstanding.** What remains is polish and production
  hardening, listed under [Remaining work](#remaining-work).

## V1 — five phases

| Phase | Scope | Status |
|---|---|---|
| 1 | Foundation: FastAPI, SQLAlchemy models, schemas, Next.js shell, Docker Compose, CI | Complete |
| 2 | Search and source collection, Tavily integration, WebSocket progress, dedupe, credibility | Complete |
| 3 | Claim extraction, knowledge fusion (IKF), graph and evidence views | Complete |
| 4 | Contradiction detection, gaps, JEV decision engine, self-correction loop and stops | Complete |
| 5 | Report generation, session history, PDF export, replayable activity log, UI polish | Complete |

Beyond the original plan: durable `session_events` replay, per-session LLM budgets,
HTTP rate limiting, readiness probe, session reconciliation on startup, and one-click
synthesis retry.

## V2 — Adaptive Research Intelligence

| Workstream | Scope | Status |
|---|---|---|
| 2.1 | Long-term memory: cross-session claims/sources/strategies, decay, recall | Complete |
| 2.2 | IKF 2.0: entity resolution, temporal versions, provenance, evidence strength | Complete |
| 2.3 | Better research state: facet coverage, gaps, information gain, budget telemetry | Complete |
| 2.4 | Offline RL: transition recording, dataset, tabular shadow policy, JEV baseline | Complete |
| 2.5 | Adaptive model router: local-first ladders, cooldowns, cost-aware routing | Complete |
| 2.6 | Evaluation lab: JEV vs RL, dataset stats, policy activation, metric comparison | Complete |

Frontend resilience also landed: active-run resume after reload, reconnecting socket
with `after_seq` gap fill, and a visible Live/Reconnecting state.

## Verified gates

Re-measured on 2026-12-02:

| Check | Result |
|---|---|
| `pytest -q` (from `backend/` or the repo root) | 336 passed |
| `ruff check app tests` | clean, pinned by `backend/pyproject.toml` |
| `mypy app` | clean (83 files) |
| `npm test` | 16 passed |
| `tsc --noEmit`, `eslint .` | clean |
| `next build` | compiles, 6/6 static pages |
| `alembic upgrade head` + `alembic check` | migration 003 matches the models |
| CI | backend lint/types/migrations/pytest (coverage floor 85) and frontend lint/test/build |

## Remaining work

No planned phase is left. These are the known gaps, roughly in priority order.

### Post-V2 polish

- Knowledge graph does not yet render edge provenance even though the API stores it.
- Facet panel cannot distinguish “searched, found nothing” from “not searched yet”.
- `research_orchestrator._run()` is large (~470 lines of loop logic); split before the
  next loop change.
- Facet attribution is keyword-based; an LLM-refined pass is the natural refinement.
- `frontend/lib/timeline.ts` cannot be imported by Node, so its merge logic is only
  verified in the browser.

### Deferred from the reliability review

- Structured model output instead of free-text parsing.
- Unused domain/filter inputs.
- Additional output formats beyond JSON/HTML/PDF.
- Contradiction batching.

### Production hardening

- Authentication is a single static API key; there are no user accounts or per-user
  data isolation.
- Rate limits and budgets are in-process, so they reset on restart and do not span
  replicas.
- No automated deploy job; CI builds and tests but does not publish.
- Free hosting sleeps and has 512 MB RAM; see [DEPLOYMENT.md](DEPLOYMENT.md) for the
  consequences.

## Open operational notes

- SQLite is the development database; deployments must use PostgreSQL.
- Deep runs may spend up to 30 minutes and 500 model calls by design.
- Provider capacity errors (Gemini 503, Groq 429) are handled by the router and are
  visible in `llm_routing` telemetry rather than hidden.
