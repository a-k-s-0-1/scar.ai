# Deployment (free)

The stack is a Next.js frontend, a FastAPI backend with WebSockets, and PostgreSQL.
That combination runs for $0 on three free tiers:

| Piece | Service | Free tier | Why this one |
|---|---|---|---|
| Frontend | [Vercel Hobby](https://vercel.com/docs/plans/hobby) | 1M edge requests, 100 GB bandwidth, 100 deploys/day | First-class Next.js hosting, preview URLs |
| Backend | [Render](https://render.com/docs/free) | 750 instance hours/month, 512 MB RAM, Docker | WebSockets supported, no credit card |
| Database | [Neon](https://neon.com/docs/introduction/plans) | 100 CU-hours/month, 0.5 GB storage, scale to zero | Managed Postgres that does not expire |

Redis is optional: the cache manager falls back to in-memory, so skip it on free
tiers. A Render free Postgres exists, but it **expires after 30 days**; Neon does
not, which is why the database lives there.

## Before you start

You need accounts on Vercel, Render and Neon, plus these API keys:

- **Tavily** — <https://tavily.com> (search)
- **Google AI Studio** — Gemini key (bulk extraction)
- **Groq** — <https://console.groq.com> (deep reasoning and reports)

Generate a long random value for the application API key as well:
`python -c "import secrets; print(secrets.token_urlsafe(32))"`. This is the only
credential the browser uses; it is visible to anyone who opens the frontend, so treat
it as a shared access token, not a secret.

## 1. Database — Neon

1. Create a project and a database (Postgres 16 is fine).
2. Copy the connection string. Convert it for SQLAlchemy's asyncpg driver:

```
postgresql://USER:PASSWORD@HOST/DBNAME?sslmode=require
        ↓
postgresql+asyncpg://USER:PASSWORD@HOST/DBNAME?ssl=require
```

Keep `ssl=require`; asyncpg does not accept `sslmode`.

3. Leave the schema empty. The backend runs `alembic upgrade head` on startup when
   `ENVIRONMENT` is not `development`.

## 2. Backend — Render

1. **New → Web Service → Build and deploy from a Git repository.**
2. Repository: this repo. **Root directory:** `backend`. **Runtime:** Docker.
3. Instance type: **Free**.
4. Environment variables:

| Variable | Value |
|---|---|
| `ENVIRONMENT` | `production` |
| `API_KEY` | the random token you generated |
| `DATABASE_URL` | `postgresql+asyncpg://...?ssl=require` |
| `CORS_ORIGINS` | `["https://your-app.vercel.app"]` (add the Render URL only if you call the API directly) |
| `TAVILY_API_KEY` | Tavily key |
| `GEMINI_API_KEY` | Google AI Studio key |
| `GROQ_API_KEY` | Groq key |
| `LLM_FAST_TIER_ENABLED` | `true` (Groq fast tier; set `false` to skip it) |
| `GROQ_FAST_MODEL` | `llama-3.1-8b-instant` (must differ from `GROQ_MODEL`) |
| `LOG_LEVEL` | `INFO` |

Do **not** set `ENVIRONMENT=development`: that switches the schema to `create_all`
(not migrations) and relaxes API-key enforcement.

### Accounts and payments

The application starts with `PAYMENT_PROVIDER=dev`, which is a local simulator and
is refused outside development. A deployment that should take money needs:

| Variable | Value |
|---|---|
| `PAYMENT_PROVIDER` | `razorpay` |
| `RAZORPAY_KEY_ID` | Razorpay key id (`rzp_live_…`) |
| `RAZORPAY_KEY_SECRET` | Razorpay key secret |
| `RAZORPAY_WEBHOOK_SECRET` | the secret you set on the webhook below |

Then in the Razorpay dashboard add webhook `https://<service>.onrender.com/api/billing/webhook`
with the events `payment.captured` and `order.paid`, using the webhook secret above.
Checkout alone is not enough: the webhook is what fulfils a purchase when the
customer's browser never returns to the site. Deploying with the `dev` provider
leaves the pricing page saying buying is switched off (`PAYMENT_PROVIDER=disabled`)
or simulating (`dev`); it never charges.

Run the additive migration before serving traffic: `alembic upgrade head` (migration
`004_accounts_and_billing`) creates the seven new tables without altering any
research table. The development `create_all` path seeds the package catalogue itself.

5. Health check path: `/health`.
6. Deploy, then confirm `https://<service>.onrender.com/health` returns 200. If the
   service logs a startup error, read the migration line first — a bad `DATABASE_URL`
   fails there.

Docker notes:

- Render injects `PORT`. The Dockerfile starts uvicorn on `8000`; if your service
  expects the injected port, set `PORT=8000` in the service environment or change the
  start command to `--port ${PORT:-8000}`.
- The container filesystem is ephemeral. Anything written to SQLite is lost on
  redeploy, which is why `DATABASE_URL` must point at Neon.

## 3. Frontend — Vercel

1. **Add New → Project**, import this repository.
2. **Root Directory:** `frontend`. Framework preset: Next.js.
3. Environment variables (all are baked in at build time, so set them before the
   first deploy):

| Variable | Value |
|---|---|
| `NEXT_PUBLIC_API_URL` | `https://<service>.onrender.com` |
| `NEXT_PUBLIC_WS_URL` | `wss://<service>.onrender.com` |
| `NEXT_PUBLIC_API_KEY` | the same value as `API_KEY` |

4. Deploy, open the Vercel URL, and start a quick research run.

## 4. Close the loop

- Put the final Vercel URL into the backend's `CORS_ORIGINS` and redeploy the
  backend. A wrong origin shows up as a browser CORS error, not a server error.
- Preview deployments get a new `*.vercel.app` hostname each time. Either test on the
  production domain or add the preview hostnames to `CORS_ORIGINS`.
- Verify in this order: `/health` → session list loads → a quick run streams → the
  report and PDF export work.

## Free-tier behaviour you must plan for

| Limitation | Effect | Mitigation |
|---|---|---|
| Render spins down after 15 idle minutes | First request takes ~1 minute; open WebSockets drop | The UI reconnects and fills the gap with `after_seq`; expect a slow first load |
| 512 MB RAM | Large concurrent runs can be killed | Keep one research run at a time; use `quick` for demos |
| 750 instance hours/month | One always-on service uses ~730 hours | Fine for a single service; spinning down saves hours |
| Neon scales to zero | First query after idle is slower | Acceptable for a demo |
| Free egress and provider quotas | Tavily/Gemini/Groq rate limits are shared | The router cools down failing providers; runs may fall back |
| Ephemeral filesystem | SQLite data disappears | Use Neon; never deploy with the default SQLite URL |

## Alternatives

- **Fly.io** is viable but its free plan now requires a card for the monthly $5
  allowance, and a managed Postgres cluster is paid from that allowance.
- **Koyeb** and **Hugging Face Spaces** can host the Docker backend with sleep on
  idle; both are acceptable if Render is unavailable in your region.
- **Oracle Cloud Always Free** gives a real VM (no sleep) but requires a card and
  manual TLS/process management.
- **Render free Postgres** works for a 30-day demo only; it expires.

## Production checklist

Before calling a deployment production-ready, see the hardening list in
[STATUS.md](STATUS.md#production-hardening): the operator key still sees every
session, rate limits are in-process, the gateway has not been exercised with a live
Razorpay key, and there is no automated deploy job.
