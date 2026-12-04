# Accounts, Credits and Payments

> **Status:** shipped. The original brief is `subscription.md`; this note records
> what the code actually does. Project state: [STATUS.md](STATUS.md).

The product is not a subscription. An account buys *credits*, one credit pays for
one research run at one depth. A run at a depth with no credit left waits for a
pack to be bought.

## 1. The three credit buckets

| Bucket | Spends on | Unit price | Starter pack |
|---|---|---|---|
| `basic` | quick runs (`shallow`) | ₹0.80 | 3 |
| `standard` | standard runs | ₹2.00 | 1 |
| `deep` | deep runs | ₹4.00 | 1 |

A depth only spends its own bucket: a standard run with no standard credit is
refused with the packs that cover it, even when basic credits remain. The starter pack is granted once, as a
single `credit_transactions` row, and never reset or topped up.

## 2. Packs

| Pack | Price | basic / standard / deep | Value | Saves |
|---|---|---|---|---|
| Starter | Free (signup only) | 3 / 1 / 1 | ₹6.00 | — |
| Quick | ₹11 | 5 / 2 / 1 | ₹12.00 | ₹1 (8%) |
| Standard | ₹25 | 10 / 4 / 2 | ₹24.00 | - |
| Deep | ₹45 | 20 / 10 / 5 | ₹56.00 | ₹11 (20%) |
| Research | ₹80 | 40 / 20 / 12 | ₹120.00 | ₹40 (33%) |

The values are computed from the unit prices by `app/services/billing/packages.py`,
so changing an env unit price re-prices every pack without a migration. Prices and
charges are in paise; no float touches money.

Every purchase is additive: the credits are written to `credit_transactions` and
`credit_balances` is updated in the same transaction, so the balance and ledger can
never disagree.

## 3. Accounts and sessions

`users` stays the principal registry (one per API key). `accounts` links to it
one-to-one with a unique `user_id`; an account signs up with an email and password,
and every session, claim and purchase hangs off the same `user_id` the research
tables already use, so the existing sessions belong to the new account.

- Passwords are hashed with PBKDF2-SHA256 (600 000 iterations, per-password salt).
- Login tokens are opaque 32-byte strings; only their SHA-256 hash is stored in
  `auth_sessions`, so a database read cannot replay a session.
- A token expires after `AUTH_SESSION_TTL_DAYS` (30); `POST /api/auth/logout`
  deletes the session row.
- Two credentials reach the API: `X-API-Key` (the operator/service identity — it
  spends no credit and sees every session) and `Authorization: Bearer <token>`
  (the account, which is charged).
  A token is accepted in the WebSocket URL as `?token=` because browsers cannot
  set headers there.
- The auth endpoints are the only ones reachable without a credential, and are rate
  limited to 10 requests a minute per client IP.

## 4. Schema (migration `004_accounts_and_billing`)

Additive only: no research table is altered.

- `accounts(id, user_id UNIQUE → users CASCADE, email UNIQUE, password_hash,
  display_name, is_active, created_at, updated_at)`.
- `auth_sessions(id, account_id → accounts CASCADE, token_hash UNIQUE, expires_at,
  created_at, last_used_at)`.
- `credit_balances(account_id PK → accounts CASCADE, basic, standard, deep,
  updated_at)` — one row per account.
- `credit_transactions(id, account_id → accounts CASCADE, kind, basic, standard,
  deep, reason, purchase_id UNIQUE NULL, created_at)` — the ledger; a pack can
  grant once because its purchase id is unique in the ledger.
- `packages(code PK, name, kind, price_paise, currency, basic, standard, deep,
  value_paise, saving_paise, saving_percent, active)` — the catalogue, seeded at
  startup by `ensure_package_catalog`.
- `purchases(id, account_id → accounts CASCADE, package_code → packages RESTRICT,
  provider, provider_order_id, provider_payment_id NULL, amount_paise, currency,
  status, credits_basic/standard/deep, created_at, paid_at)` — the fulfilment
  record, unique per account and provider order.

## 5. Payments — Razorpay

1. `POST /api/billing/checkout {package_code}` creates the order at the provider
   and a `purchases` row with status `created`, then returns the order and the
   **public** key id. The key secret never leaves the server.
2. The browser opens Razorpay Checkout with `order_id`.
3. On success the browser posts `{purchase_id, order_id, payment_id, signature}`
   to `/api/billing/verify`; the server recomputes the HMAC-SHA256 of
   `order_id|payment_id` with the key secret and only credits on a match.
4. Razorpay also calls `POST /api/billing/webhook` (verified with
   `X-Razorpay-Signature` over the raw body), so a payment succeeds even when the
   browser never returns — the two paths cannot double-grant, because fulfilment
   is one conditional `UPDATE ... WHERE status='created'`.
5. Verification also queries the provider for the order: a `paid` order is
   fulfilled even if the first callback raced it, and a failed payment never adds
   credits.

`PAYMENT_PROVIDER=dev` is the local simulator: checkout settles immediately and
no network call is made (and it is refused unless `ENVIRONMENT=development`).
`PAYMENT_PROVIDER=disabled` hides buying but leaves bought credits usable.

## 6. API surface

| Method | Path | Credential | Purpose |
|---|---|---|---|
| `POST` | `/api/auth/signup` | none | Create an account and grant the starter pack |
| `POST` | `/api/auth/login` | none | Issue a session token |
| `POST` | `/api/auth/logout` | bearer | Revoke the session |
| `GET` | `/api/auth/me` | bearer | The account and its balances |
| `GET` | `/api/billing/packages` | none | The catalogue and unit prices |
| `GET` | `/api/billing/status` | none | Payments enabled, provider, currency |
| `POST` | `/api/billing/checkout` | bearer | Create a purchase and order |
| `POST` | `/api/billing/verify` | bearer | Verify a checkout signature |
| `POST` | `/api/billing/webhook` | Razorpay signature | Fulfil a paid order |
| `POST` | `/api/billing/purchases/{id}/dev-pay` | bearer | Dev only: settle immediately |
| `GET` | `/api/billing/purchases` | bearer | The account's purchases |

Error codes are part of the envelope: a start rejected for credit is 402 with
code `InsufficientCredits`, and its details list the packs that cover the depth.

## 7. Frontend surfaces surfaces

| Path | What it is |
|---|---|
| `/signup`, `/login` | Email/password forms, both keeping `?next=` |
| `/pricing` | The five packs, unit prices and the checkout button |
| `/app` | The console, behind `AuthGate`: it restores the token and redirects signed-out visitors to `/login?next=…` |
| console header | `AccountMenu`: the three balances, buy, log out |
| start form | Shows the packs and "Buy credits" on `InsufficientCredits` |

## 8. Configuration

All settings are in `backend/app/config.py` and documented in
`backend/.env.example`: `PAYMENT_PROVIDER`, `RAZORPAY_KEY_ID`,
`RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`, `PAYMENT_CURRENCY`,
`CREDIT_UNIT_PRICE_PAISE_*`, `STARTER_PACK_*`, `AUTH_SESSION_TTL_DAYS`,
`AUTH_PASSWORD_MIN_LENGTH`.

## 9. Tests

- Backend: `tests/test_accounts_and_credits.py` (accounts, starter pack, ledger,
  depth isolation), `tests/test_billing.py` (checkout, verification, webhook
  idempotency), plus migration coverage in `tests/test_migrations.py`.
- Frontend: `lib/pricing.test.ts`, `lib/razorpay.test.ts`,
  `lib/redirect.test.ts` — pure helpers run under `node --test`.

## 10. Known limits

- A live Razorpay checkout with real keys has not been exercised from this repo;
  the gateway is covered by a fake in tests and by the `dev` provider.
- Rate limits and credit checks are in-process, like the rest of the API.
- One currency (INR) and one paid pack catalogue; a second currency would need a
  catalogue per currency rather than a conversion.
