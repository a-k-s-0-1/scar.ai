# Security Audit

Scope: uncommitted accounts, credits/billing, session-ownership and RL/evaluation changes in the working tree.

## Fixed

### 1. Service-key bypass in development — fixed

`verify_service_key` still accepts a missing header in development so a fresh clone runs with no setup, but `Settings` now normalises `ENVIRONMENT` and refuses to start when it is not `development` and `API_KEY` is empty, whitespace, or the shipped `DEV_DEFAULT_API_KEY`. A deployment that forgets `ENVIRONMENT=production` is no longer silently open: it runs development semantics only when it explicitly says development.

Covered by `tests/test_service_key_config.py` (empty, whitespace, default key, case-insensitive environment, real key accepted).

### 2. Cross-account trajectory export — fixed

`backend/app/api/routes/evaluation.py` resolves one `owner` per request: the account's `users.id`, or `None` for the service identity only. That value now scopes:

- `GET /dataset`, `GET /dataset/export`, `GET /dataset/stats` (dataset build and every counter),
- `POST /dataset/build` and `POST /dataset/backfill` (build, backfill candidates and per-session guard),
- `POST /run` (replayed dataset and the learned model),
- `POST /policies/train` (an account trains a `user`-scoped policy from its own runs; the service trains the global one),
- `POST /policies/{id}/activate` (an account may activate only a `user` policy it owns; a foreign id answers like a missing one).

Covered by `tests/test_evaluation_ownership.py`: two accounts with separate sessions see only their own dataset/export/stats, train only on their own transitions, and cannot activate each other's policy, while the service key keeps the cross-owner view.

## Open — Warning

### 3. Port bindings (`docker-compose.yml`)

Ports 8000 (API), 5432 (Postgres), and 6379 (Redis) are published as `"host:container"`, which binds to all interfaces. Bind to `127.0.0.1:` for local development, or keep the database and Redis unpublished.

## Residual (by design, noted for release)

Evaluation *runs* (`/results`, `/results/{id}`) are shared history: the table has no owner column, and rows contain aggregate and per-session metrics only (no transcripts, memory text or source content). Add an owner column before treating run history as per-account; until then it is an operator/shared view.

## Passed

- Password storage: scrypt with a per-hash salt and a dummy hash for unknown emails.
- Session tokens: SHA-256 hashed at rest, compared in constant time.
- Rate limiting on signup and login. `TRUST_FORWARDED_FOR` defaults to `False`.
- Trajectory routes (`/sessions/{id}/trajectory`, `/decisions`, `/predictions`, `/state`): `CurrentUser` plus `load_authorized_session` ownership check.
- WebSocket: fails closed on token and API-key paths; refuses other accounts' sessions before accepting.
- Session listing scoped to the caller's `user_id`.
- Billing: ownership on checkout, verify, and dev-pay; webhook signature verified before any action; `fulfil_purchase` is idempotent (conditional update).
- Razorpay: HMAC-SHA256 checkout and webhook verification with the right secrets.
- Dev payment provider: refused unless `ENVIRONMENT=development` (`config.py` validator).
- `checkout_status` is public by design and returns only non-sensitive configuration.
- `.env` and `backend/.env` are not tracked by git.
