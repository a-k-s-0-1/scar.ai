# SCAR Subscription, Credits and Payments Plan

**Status:** Plan for approval. Written 2026-12-03. This file is documentation only:
no code, migration, config or test is changed by saving it.

---

## 1. Goal

Turn SCAR from an unauthenticated research console into an account-based product with:

- email/password signup and login before any research can start;
- a one-time free starter pack;
- per-depth research credits;
- four paid packs whose credit counts and prices both increase;
- a Razorpay payment path for the packs (with a development simulator).

---

## 2. Current state

- `users` is only an API-key principal: `id`, `api_key`, `created_at`. Nothing creates
  user rows today.
- `research_sessions.user_id` exists but is never set.
- Every route depends on `ApiKeyAuth`; the browser sends the public
  `NEXT_PUBLIC_API_KEY` and the WebSocket sends `?api_key=`.
- There are no accounts, no per-user isolation, no credits and no payments.
- Depths are `shallow`, `standard`, `deep` (`depth_config.py`).
- 336 backend tests and 16 frontend tests are green. Development builds the schema with
  `create_all`; every other environment uses Alembic (currently revision `003`).

---

## 3. Product rules

### 3.1 Accounts

- Signup and login are required before the console can be used.
- Signup fields: email, password (minimum 8 characters), optional display name.
- Passwords are hashed with `hashlib.scrypt` (no new dependency).
- Login returns an opaque bearer token; the browser stores it and sends
  `Authorization: Bearer <token>`.
- Sessions are server-side records with a 30-day expiry; logout revokes the token.
- The existing `X-API-Key` stays available as a service/CLI identity. It is not a user
  account and is never sent by the browser.

### 3.2 Free starter pack

- **One-time grant at signup: 3 basic, 1 standard, 1 deep.**
- **No daily reset.** The grant is recorded once per account; signing out and back in
  does not grant it again.
- The starter pack is worth ₹8.40 at the unit prices below. It is not purchasable.

### 3.3 Credits

- Credits are tracked separately for basic, standard and deep.
- Starting a research consumes exactly one credit at the chosen depth.
- If the account has no credit for the chosen depth, the request returns
  `InsufficientCredits` with the package catalogue so the UI can send the user to pricing.
- Service/API-key requests are exempt from credit checks.
- Packs add credits for each depth; they are the only way to get more.

---

## 4. Pricing

Unit costs used for package valuation:

| Depth | Unit price |
|---|---|
| Basic | ₹0.80 (80 paise) |
| Standard | ₹2.00 (200 paise) |
| Deep | ₹4.00 (400 paise) |

All prices are stored and charged in paise.

| Package | Price | Basic | Standard | Deep | Unit value | Saving |
|---|---|---|---|---|---|---|
| Starter | Free | 3 | 1 | 1 | ₹8.40 | — |
| Pack 1 | **₹11** | 5 | 3 | 2 | ₹18 | ₹7 (38.9%) |
| Pack 2 | **₹25** | 10 | 5 | 3 | ₹30 | ₹5 (16.7%) |
| Pack 3 | **₹45** | 20 | 10 | 6 | ₹60 | ₹15 (25.0%) |
| Pack 4 | **₹80** | 40 | 20 | 12 | ₹120 | ₹40 (33.3%) |

Notes:

- Every pack increases each credit count and the price.
- The starter pack is free and one-time only.
- There is **no recurring subscription** in this plan: no monthly price or cadence was
  specified. The credit ledger is designed so a monthly grant can be added later.
- No custom per-depth top-ups. Only the four packs plus the starter.

---

## 6. Authentication design

### 6.1 Passwords and tokens

- `hashlib.scrypt` with `n=2^14`, `r=8`, `p=1`, 16-byte random salt, 32-byte key.
- Stored format includes the parameters and salt so the work factor can be upgraded:
  `scrypt$16384$8$1$<salt_b64>$<key_b64>`.
- 32 random bytes for a token, URL-safe; the database stores only the SHA-256 hex hash.
- 30-day expiry; logout sets `revoked_at`.
- Login uses a dummy hash when the email is unknown so timing does not reveal whether
  an account exists. Duplicate email returns `409`; bad credentials return a generic
  `401`.

### 6.2 Auth endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/signup` | Create account, grant starter pack, return token |
| POST | `/api/auth/login` | Verify password, return token |
| POST | `/api/auth/logout` | Revoke the current token |
| GET | `/api/auth/me` | Account, balances and starter status |

Auth endpoints are rate-limited per client IP (default 10/min).

### 6.3 Explicit non-goals

- No password reset (needs an email service).
- No email verification.
- No OAuth/social login.
- No account deletion UI.

These are documented follow-ups, not part of this implementation.

---

## 7. Technical design

### 7.1 Schema strategy

The change is **additive**:

- The existing `users` table remains the principal registry used by
  `research_sessions.user_id`.
- A new `accounts` row holds credentials and is linked 1:1 to a legacy `users` row.
- Signup creates a `users` row with a random inert `api_key` and the corresponding
  `accounts` row. The random key is not accepted for authentication (only the
  configured service key is).
- No existing table is altered. Development `create_all` can therefore add the new
  tables to the existing dev database without a SQLite table rebuild, and the Alembic
  migration only creates new tables.

### 7.2 Migration 004 (`004_accounts_and_billing`, down `003_durable_state`)

| Table | Key columns |
|---|---|
| `accounts` | `id`, `user_id` unique FK users CASCADE, `email` unique indexed, `password_hash`, `display_name`, `is_active`, `starter_pack_granted_at`, `created_at` |
| `auth_sessions` | `id`, `account_id` FK accounts CASCADE indexed, `token_hash` unique indexed, `created_at`, `expires_at` indexed, `revoked_at` |
| `credit_balances` | PK (`account_id`, `depth`), `balance`, `updated_at`, check `balance >= 0` |
| `credit_transactions` | `id`, `account_id` indexed, `depth`, `amount`, `kind`, `balance_after`, `package_code`, `reference`, `created_at` |
| `packages` | `code` PK, `name`, `kind`, `price_paise`, `currency`, `credits_basic`, `credits_standard`, `credits_deep`, `active`, `sort_order`, `created_at` |
| `purchases` | `id`, `account_id` indexed, `package_code` FK packages, `provider`, `provider_order_id` unique indexed, `provider_payment_id` unique indexed, `status` indexed, `amount_paise`, `currency`, `credits` JSON, `created_at`, `paid_at`, `failure_reason` |

Seed five package rows:

| code | name | kind | price_paise | basic | standard | deep | sort |
|---|---|---|---|---|---|---|---|
| `starter` | Starter pack | starter | 0 | 3 | 1 | 1 | 0 |
| `pack_11` | Research pack | paid | 1100 | 5 | 3 | 2 | 10 |
| `pack_25` | Research pack 25 | paid | 2500 | 10 | 5 | 3 | 20 |
| `pack_45` | Research pack 45 | paid | 4500 | 20 | 10 | 6 | 30 |
| `pack_80` | Research pack 80 | paid | 8000 | 40 | 20 | 12 | 40 |

`ensure_package_catalog()` is idempotent and runs after `prepare_database()` in every
environment, so development `create_all` databases also get the rows.

### 7.3 Backend modules

- `app/services/auth/passwords.py` — scrypt hash/verify.
- `app/services/auth/service.py` — signup, login, token issue/resolve/revoke, starter
  grant, account lookup, balances.
- `app/services/billing/credits.py` — atomic per-depth consume, grant, ledger.
- `app/services/billing/packages.py` — catalogue, unit prices, value/savings,
  `ensure_package_catalog`.
- `app/services/billing/purchases.py` — create, verify/fulfil idempotently.
- `app/integrations/payments/` — `base.py`, `dev.py`, `razorpay.py`, `factory.py`.
- `app/api/routes/auth.py`, `billing.py`; schemas in
  `app/api/schemas/auth.py`, `billing.py`.

### 7.4 Dependencies and ownership

- `AuthContext(account | None, is_service, token)`.
- `CurrentUser` accepts a Bearer token or the configured `X-API-Key` (service).
- `SessionUser` requires a Bearer account; the service identity gets `401` on account
  endpoints.
- `load_authorized_session(session_id, db, auth)` returns the session or a `404` when
  it does not exist or belongs to another account.
- Replace `ApiKeyAuth` across the routes with `CurrentUser`; rate-limit identifiers
  become the account id, or `service`.
- Session list filters by the account's `user_id`; the service identity sees all.
- Every per-session route (research get/stop/events, knowledge, reports, evidence,
  trajectory, memory session/promote) checks ownership.
- Legacy sessions with `user_id = NULL` remain visible only to the service identity.
- WebSocket auth accepts `?token=` or `?api_key=`. An existing session owned by another
  account is refused; unknown session ids still open (the stream carries no data).

### 7.5 Research start flow

1. Authenticate and rate-limit.
2. Validate the question and depth.
3. Service identity: skip billing.
4. Try to consume one credit for the depth atomically
   (`UPDATE ... WHERE balance > 0`). On success, create the session with the account's
   `user_id`, write the ledger row in the same transaction, commit, launch, `201`.
5. No credit: return `402 InsufficientCredits` with the package catalogue and payment status.
6. Existing API-key tests continue to start research with no credits.

### 7.6 Payments (Razorpay)

- Provider interface with a development gateway and a Razorpay gateway.
- `POST /api/billing/checkout` requires a Bearer account, loads the package from the
  database, creates a `purchases` row and a provider order, and returns the public
  `key_id`, `order_id`, amount and package data.
- The frontend loads Razorpay Checkout and calls `POST /api/billing/verify` with
  `purchase_id`, `order_id`, `payment_id` and signature.
- The server verifies `HMAC-SHA256(order_id + "|" + payment_id, key_secret)` with
  `hmac.compare_digest`, marks the purchase `paid` conditionally, and grants the credits
  from the package snapshot exactly once.
- `POST /api/billing/webhook` verifies `X-Razorpay-Signature` over the raw body with the
  webhook secret, checks the amount and currency, and uses the same idempotent fulfil
  path.
- `POST /api/billing/purchases/{id}/dev-pay` exists only in development with the dev
  provider; it returns `404` in every other environment.
- `PAYMENT_PROVIDER=disabled` hides buying. Production must set `razorpay` plus both
  keys or the app refuses to start.
- The public package catalogue is `GET /api/billing/packages`; purchase history is
  `GET /api/billing/purchases` for the signed-in account.

### 7.7 Configuration

| Setting | Default |
|---|---|
| `PAYMENT_PROVIDER` | `dev` (allowed: `disabled`, `dev`, `razorpay`) |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | empty |
| `CREDIT_UNIT_PRICE_PAISE_BASIC` | 80 |
| `CREDIT_UNIT_PRICE_PAISE_STANDARD` | 200 |
| `CREDIT_UNIT_PRICE_PAISE_DEEP` | 400 |
| `AUTH_SESSION_TTL_DAYS` | 30 |
| `AUTH_PASSWORD_MIN_LENGTH` | 8 |
| `HTTP_RATE_LIMIT_AUTH_PER_MINUTE` | 10 |

Validation: `dev` payments are allowed only when `ENVIRONMENT=development`;
`razorpay` requires `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`.

### 7.8 Frontend

- `AuthProvider` / `useAuth`: token in `localStorage`, `GET /me` on load, login, signup,
  logout, refresh, statuses `loading | authenticated | unauthenticated | error`.
- `lib/api.ts`: Bearer only (remove `NEXT_PUBLIC_API_KEY`), typed `ApiError`
  (`status`, `code`, `details`), auth/billing calls, WS `?token=`.
- Pages:
  - `/login` (reads `next`, prevents open redirects);
  - `/signup`;
  - `/pricing` (public catalogue, five cards, unit prices, buy,
    development simulate, Razorpay checkout, success/error);
  - `/app` guarded, redirecting to `/login?next=/app`.
- App header account menu: balances for basic/standard/deep, "Buy credits", "Log out".
- Landing navbar/footer: Pricing and Sign in links.
- `ResearchForm`: `InsufficientCredits` shows the purchase message; balances refresh
  after a start.
- Pure helpers with tests: `lib/pricing.ts`, `lib/razorpay.ts`.
- Existing design tokens only (Prussian blue/orange, IBM Plex); no new palette.

Pricing page sketch:

```
SCAR · Pricing · Sign in · Launch webapp
────────────────────────────────────────────────────────────────
Simple pricing
Start free. Pay only when you need more depth.

[Starter   Free]  [₹11  5/3/2]  [₹25  10/5/3]  [₹45  20/10/6]  [₹80  40/20/12]
 3/1/1            value ₹18      value ₹30       value ₹60        value ₹120
 one-time         save ₹7        save ₹5         save ₹15         save ₹40

Unit price: basic ₹0.80 · standard ₹2 · deep ₹4
Each research uses one credit at its depth. Buy a pack when a depth runs out.
```

---

## 8. Implementation roadmap

1. **Schema and seed:** models, migration 004, `ensure_package_catalog`, extend the
   migration tests; verify upgrade + `alembic check` on a fresh temp SQLite.
2. **Auth:** password/token services, auth routes, schemas, dependencies, signup starter
   grant, auth tests.
3. **Credits and packages:** atomic consumption, ledger, catalogue/value calculations,
   package tests.
4. **Payments:** provider interface, dev gateway, Razorpay order/signature/webhook,
   purchase idempotency and tests.
5. **Ownership retrofit:** replace `ApiKeyAuth`, session filters and access checks, WS
   token support, ownership tests.
6. **Research start gate:** 402 responses, ledger wiring, service bypass; keep the
   existing 336 tests green.
7. **Frontend auth:** provider, login/signup, guard, account menu, API client.
8. **Frontend pricing:** catalogue, cards, Razorpay/dev purchase, pure helper tests.
9. **Docs and verification:** update `.env.example`, README, REFERENCE, STATUS,
    DEPLOYMENT and a monetization note; run the full gates.

---

## 9. Tests

Backend:

- Auth: signup with starter 3/1/1; duplicate email; weak password; login; wrong
  password; `/me`; logout revocation; expired token; password hashes are not plaintext;
  service identity rejected on account endpoints; API key still works on research.
- Credits: consume per depth; no negative balance; no credit → `InsufficientCredits`; service
  bypass; ledger row per consume; starter granted once; package grants 5/3/2,
  10/5/3, 20/10/6 and 40/20/12.
- Billing: catalogue and all values/savings; starter not purchasable; dev pay grants
  once; production dev-pay is 404; Razorpay order creation and signature verification
  with mocked HTTP; webhook good/bad signature; amount mismatch; settings validation.
- Ownership: user A cannot read/stop/list user B's sessions; service sees all; legacy
  NULL sessions are service-only.
- Migration: 004 tables/indexes/seed, `alembic check` clean, downgrade removes them.
- All existing 336 tests remain green.

Frontend: pricing maths, Razorpay option builder; the existing 16 tests
remain green. No UI test framework is added; pages are typechecked, linted, built and
smoke-checked.

---

## 10. Verification

- `cd backend && ../.venv/Scripts/python.exe -m pytest -q`
- `../.venv/Scripts/python.exe -m ruff check app tests`
- `../.venv/Scripts/python.exe -m mypy app`
- `../.venv/Scripts/python.exe -m pytest tests/test_migrations.py -q`
- Fresh temporary SQLite: `alembic upgrade head` then `alembic check` (no new operations).
- `cd frontend && npx tsc --noEmit && npm run lint && npm test && npm run build`
- Run backend + `next dev`, then in the browser:
  - signup → balances 3/1/1;
  - start a basic research → one basic consumed;
  - exhaust a depth → the packs prompt appears and no research starts;
  - buy the ₹11 pack in development via the simulator → balances +5/3/2;
  - start again → research starts while credits remain;
  - logout → `/app` redirects to `/login`; wrong password → error; correct → console.

---

## 11. Limits and open decisions

- **No recurring subscription** is priced or built. A monthly plan needs a price and a
  cadence; the ledger supports adding it later.
- **No daily free reset.** The starter pack is one-time, as confirmed.
- **Live Razorpay** needs the owner's test/live keys and webhook secret. The code is
  tested with mocked transport and HMAC; a live checkout cannot be verified here.
- Legacy research sessions (`user_id = NULL`) remain service-only; new accounts do not
  claim them.
- Long-term memory and the RL evaluation pages remain global to signed-in users, as
  today; per-user scoping is a separate change.
- The PostgreSQL schema is equivalent by construction (same tables, columns and
  indexes) but no local PostgreSQL run is planned.

---

## 12. Acceptance criteria

- `subscription.md` exists and contains this plan; **no other file is created or
  modified** by the documentation task.
- When implemented later:
  - signup/login gate the console;
  - the one-time starter pack is 3/1/1 and never resets;
  - the four packs are exactly ₹11 (5/3/2), ₹25 (10/5/3), ₹45 (20/10/6) and
    ₹80 (40/20/12);
  - a credit start consumes one credit and starts research;
  - a no-credit start is refused and points to the packs for that depth;
  - package credits persist, are auditable in the ledger, and grant exactly once;
  - all backend and frontend gates in section 10 pass.
