"""Accounts, bearer tokens, the credit ledger and per-account ownership.

The service key (``X-API-Key``) stays a first-class identity: it spends no
credit and never sees the paywall, which is what keeps the CLI and this suite
working. Every account test therefore uses a real bearer token.
"""

from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import InsufficientCreditsError
from app.database.models import Account, AuthSession, CreditTransaction
from app.services.auth.service import hash_token
from app.services.billing.credits import (
    consume_credit,
    get_balances,
    refund_credit,
)
from app.services.billing.packages import ensure_package_catalog
from app.services.session_manager import SessionManager

SERVICE_HEADERS = {"X-API-Key": "dev_api_key_jev_ikf_2026"}
QUESTION = "Does the credit ledger refuse a second start with no balance left?"

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def catalogue(db_session: AsyncSession) -> None:
    """Seed the pack catalogue in the in-memory test database."""
    await ensure_package_catalog(db_session)


@pytest.fixture(autouse=True)
def no_background_research(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never launch a real research loop from these tests."""
    monkeypatch.setattr(
        "app.api.routes.research.launch_research_task", lambda session_id: None
    )


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def signup(
    client: AsyncClient, email: str = "reader@example.com"
) -> dict:
    """Create an account and return the parsed auth response."""
    res = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "correct horse battery"},
    )
    assert res.status_code == 201, res.text
    return res.json()


async def test_signup_grants_the_starter_pack_and_returns_a_token(
    client: AsyncClient, db_session: AsyncSession, catalogue: None
) -> None:
    """Signup gives 3/1/1 once, stores no plaintext password and returns a token."""
    body = await signup(client)

    account = body["account"]
    assert account["balances"] == {"basic": 3, "standard": 1, "deep": 1}
    assert account["starter_pack_granted"] is True
    assert body["token"]
    assert body["expires_at"]

    stored = await db_session.scalar(select(Account))
    assert stored is not None
    assert stored.password_hash != "correct horse battery"
    assert stored.password_hash.startswith("scrypt$")

    record = await db_session.scalar(select(AuthSession))
    assert record is not None
    assert record.token_hash == hash_token(body["token"])
    assert record.token_hash != body["token"]


async def test_duplicate_email_and_short_password_are_refused(
    client: AsyncClient, catalogue: None
) -> None:
    """One address registers once, and a short password never reaches the hash."""
    await signup(client)

    duplicate = await client.post(
        "/api/auth/signup",
        json={"email": "READER@example.com", "password": "another password"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "EmailAlreadyRegisteredError"

    weak = await client.post(
        "/api/auth/signup",
        json={"email": "weak@example.com", "password": "short"},
    )
    assert weak.status_code == 422
    assert weak.json()["error"]["code"] == "WeakPasswordError"


async def test_login_is_generic_and_me_needs_an_account(
    client: AsyncClient, catalogue: None
) -> None:
    """A wrong password and an unknown email answer alike; /me refuses service."""
    await signup(client)

    wrong = await client.post(
        "/api/auth/login",
        json={"email": "reader@example.com", "password": "not the password"},
    )
    unknown = await client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "not the password"},
    )
    assert wrong.status_code == 401
    assert unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]

    login = await client.post(
        "/api/auth/login",
        json={"email": "reader@example.com", "password": "correct horse battery"},
    )
    assert login.status_code == 200

    me = await client.get("/api/auth/me", headers=bearer(login.json()["token"]))
    assert me.status_code == 200
    assert me.json()["email"] == "reader@example.com"

    # The service identity is not an account.
    assert (await client.get("/api/auth/me", headers=SERVICE_HEADERS)).status_code == 401
    assert (
        await client.post("/api/auth/logout", headers=SERVICE_HEADERS)
    ).status_code == 401


async def test_logout_revokes_only_the_presented_token(
    client: AsyncClient, catalogue: None
) -> None:
    """Logging out ends that session and leaves another login working."""
    body = await signup(client)
    first = body["token"]
    second = (
        await client.post(
            "/api/auth/login",
            json={"email": "reader@example.com", "password": "correct horse battery"},
        )
    ).json()["token"]

    out = await client.post("/api/auth/logout", headers=bearer(first))
    assert out.status_code == 204

    assert (await client.get("/api/auth/me", headers=bearer(first))).status_code == 401
    assert (await client.get("/api/auth/me", headers=bearer(second))).status_code == 200


async def test_expired_and_unknown_tokens_are_refused(
    client: AsyncClient, db_session: AsyncSession, catalogue: None
) -> None:
    """A token past its expiry stops working, exactly like an invented one."""
    await signup(client)
    account = await db_session.scalar(select(Account))
    assert account is not None

    token = "expired-token-value"
    db_session.add(
        AuthSession(
            account_id=account.id,
            token_hash=hash_token(token),
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
    )
    await db_session.commit()

    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 401
    assert (
        await client.get("/api/auth/me", headers=bearer("made-up-token"))
    ).status_code == 401


async def test_the_service_key_still_starts_research_without_credit(
    client: AsyncClient, db_session: AsyncSession, catalogue: None
) -> None:
    """The service identity spends no credit and is never asked to pay."""
    res = await client.post(
        "/api/research/start", json={"question": QUESTION}, headers=SERVICE_HEADERS
    )
    assert res.status_code == 201, res.text
    assert res.json()["status"] == "initializing"
    assert await db_session.scalar(select(CreditTransaction)) is None


async def test_a_credit_start_spends_one_credit_and_writes_the_ledger(
    client: AsyncClient, db_session: AsyncSession, catalogue: None
) -> None:
    """Starting at standard spends the one standard credit and records it."""
    body = await signup(client)
    headers = bearer(body["token"])

    res = await client.post(
        "/api/research/start",
        json={"question": QUESTION, "depth": "standard"},
        headers=headers,
    )
    assert res.status_code == 201, res.text
    assert (await get_balances(db_session, body["account"]["id"]))["standard"] == 0

    ledger = (
        await db_session.execute(
            select(CreditTransaction).where(CreditTransaction.kind == "consume")
        )
    ).scalars().all()
    assert len(ledger) == 1
    assert ledger[0].depth == "standard"
    assert ledger[0].amount == -1
    assert ledger[0].balance_after == 0


async def test_a_consumed_credit_is_never_reused(
    db_session: AsyncSession, client: AsyncClient, catalogue: None
) -> None:
    """Two consumptions of one credit yield one balance and then ``None``."""
    body = await signup(client)
    account_id = body["account"]["id"]

    assert await consume_credit(db_session, account_id=account_id, depth="shallow") == 2
    assert await consume_credit(db_session, account_id=account_id, depth="shallow") == 1
    assert await consume_credit(db_session, account_id=account_id, depth="shallow") == 0
    assert await consume_credit(db_session, account_id=account_id, depth="shallow") is None

    balances = await get_balances(db_session, account_id)
    assert balances["basic"] == 0
    assert balances["standard"] == 1


async def test_a_failed_run_returns_its_credit_exactly_once(
    db_session: AsyncSession, client: AsyncClient, catalogue: None
) -> None:
    """A credit is returned under its session id, and only once."""
    body = await signup(client)
    account_id = body["account"]["id"]
    session = await SessionManager.create_session(
        question=QUESTION, depth="shallow", db=db_session
    )
    assert (
        await consume_credit(
            db_session, account_id=account_id, depth="shallow", reference=session.id
        )
        == 2
    )

    assert await refund_credit(db_session, reference=session.id) is True
    assert await refund_credit(db_session, reference=session.id) is False
    assert await refund_credit(db_session, reference="never-spent") is False
    await db_session.commit()

    balances = await get_balances(db_session, account_id)
    assert balances["basic"] == 3
    refunds = (
        await db_session.execute(
            select(CreditTransaction).where(CreditTransaction.kind == "refund")
        )
    ).scalars().all()
    assert len(refunds) == 1
    assert refunds[0].reference == session.id
    assert refunds[0].amount == 1


async def test_a_run_interrupted_by_a_restart_returns_its_credit(
    db_session: AsyncSession, client: AsyncClient, catalogue: None
) -> None:
    """Reconciling a run the restart cut short gives its credit back."""
    body = await signup(client)
    account_id = body["account"]["id"]
    session = await SessionManager.create_session(
        question=QUESTION, depth="standard", db=db_session
    )
    session.status = "running"
    await consume_credit(
        db_session, account_id=account_id, depth="standard", reference=session.id
    )
    await db_session.commit()

    assert await SessionManager.reconcile_interrupted_sessions(db_session) == 1

    balances = await get_balances(db_session, account_id)
    assert balances["standard"] == 1


async def test_no_credit_names_the_packs_and_opens_no_session(
    client: AsyncClient, db_session: AsyncSession, catalogue: None
) -> None:
    """The starter standard credit is spent, then the packs are offered instead."""
    body = await signup(client)
    headers = bearer(body["token"])

    first = await client.post(
        "/api/research/start",
        json={"question": QUESTION, "depth": "standard"},
        headers=headers,
    )
    assert first.status_code == 201

    blocked = await client.post(
        "/api/research/start",
        json={"question": QUESTION, "depth": "standard"},
        headers=headers,
    )
    assert blocked.status_code == 402
    error = blocked.json()["error"]
    assert error["code"] == "InsufficientCredits"
    assert error["details"]["depth"] == "standard"
    assert {pack["code"] for pack in error["details"]["packages"]} >= {"pack_11"}

    # Nothing was opened for the refused start: only the first one exists.
    listed = await client.get("/api/sessions", headers=headers)
    assert listed.json()["total"] == 1


@pytest.mark.parametrize(
    ("depth", "starter_count"),
    [("shallow", 3), ("standard", 1), ("deep", 1)],
)
async def test_a_depth_with_no_credit_left_is_refused_with_the_packs(
    client: AsyncClient,
    db_session: AsyncSession,
    catalogue: None,
    depth: str,
    starter_count: int,
) -> None:
    """Each depth starts free while it has credit, and offers packs at zero.

    The starter pack grants 3 basic (``shallow`` spends basic), 1 standard and
    1 deep. Every start with credit left must succeed, including the last
    credit; only the start after it may be refused.
    """
    body = await signup(client, email=f"{depth}@example.com")
    headers = bearer(body["token"])
    payload = {"question": QUESTION, "depth": depth}

    for _ in range(starter_count):
        started = await client.post(
            "/api/research/start", json=payload, headers=headers
        )
        assert started.status_code == 201, started.text

    blocked = await client.post(
        "/api/research/start", json=payload, headers=headers
    )
    assert blocked.status_code == 402
    assert blocked.json()["error"]["code"] == "InsufficientCredits"


async def test_a_deep_start_with_no_credit_names_the_packs(
    client: AsyncClient, catalogue: None
) -> None:
    """The 402 carries the depth and the purchasable packs for the pricing prompt."""
    body = await signup(client)
    headers = bearer(body["token"])

    await client.post(
        "/api/research/start",
        json={"question": QUESTION, "depth": "deep"},
        headers=headers,
    )
    blocked = await client.post(
        "/api/research/start",
        json={"question": QUESTION, "depth": "deep"},
        headers=headers,
    )
    assert blocked.status_code == 402
    error = blocked.json()["error"]
    assert error["code"] == "InsufficientCredits"
    assert error["details"]["depth"] == "deep"
    assert {pack["code"] for pack in error["details"]["packages"]} >= {"pack_11"}


def test_the_402_classes_carry_the_codes_the_browser_branches_on() -> None:
    """The public codes are stable names, not the exception class names."""
    credits = InsufficientCreditsError("deep", [], {})
    assert credits.code == "InsufficientCredits"


async def test_one_account_cannot_read_or_stop_another_accounts_session(
    client: AsyncClient, catalogue: None
) -> None:
    """Another account's session answers like a missing one, and is not listed."""
    owner = await signup(client, "owner@example.com")
    other = await signup(client, "other@example.com")

    created = await client.post(
        "/api/research/start",
        json={"question": QUESTION, "depth": "shallow"},
        headers=bearer(owner["token"]),
    )
    assert created.status_code == 201
    session_id = created.json()["id"]

    owner_headers = bearer(owner["token"])
    other_headers = bearer(other["token"])

    assert (
        await client.get(f"/api/research/{session_id}", headers=owner_headers)
    ).status_code == 200
    assert (
        await client.get(f"/api/research/{session_id}", headers=other_headers)
    ).status_code == 404
    assert (
        await client.get(f"/api/research/{session_id}/knowledge", headers=other_headers)
    ).status_code == 404
    assert (
        await client.get(f"/api/research/{session_id}/report", headers=other_headers)
    ).status_code == 404
    assert (
        await client.post(f"/api/research/{session_id}/stop", headers=other_headers)
    ).status_code == 404
    assert (
        await client.delete(f"/api/sessions/{session_id}", headers=other_headers)
    ).status_code == 404

    assert (
        await client.get("/api/sessions", headers=other_headers)
    ).json()["total"] == 0
    assert (
        await client.get("/api/sessions", headers=owner_headers)
    ).json()["total"] == 1
    # The service identity still sees every session.
    assert (
        await client.get("/api/sessions", headers=SERVICE_HEADERS)
    ).json()["total"] == 1

    # The learning and memory projections follow the same ownership rule; each
    # of these once answered any signed-in account.
    assert (
        await client.get(f"/api/research/{session_id}/state", headers=other_headers)
    ).status_code == 404
    assert (
        await client.get(f"/api/research/{session_id}/state", headers=owner_headers)
    ).status_code == 200
    assert (
        await client.get(f"/api/memory/session/{session_id}", headers=other_headers)
    ).status_code == 404
    assert (
        await client.get(f"/api/memory/session/{session_id}", headers=owner_headers)
    ).status_code == 200


async def test_auth_rate_limit_cannot_be_dodged_with_x_forwarded_for(
    client: AsyncClient,
) -> None:
    """A client-supplied X-Forwarded-For must not reset the login budget.

    The header is spoofable when the API is reached directly, so trusting it
    would turn the per-IP limit into no limit at all for a password-guessing
    script that rotates it. Only a proxy the deployment trusts may set it.
    """
    statuses: list[int] = []
    for attempt in range(12):
        res = await client.post(
            "/api/auth/login",
            json={"email": "nobody@example.com", "password": "wrong password"},
            headers={"X-Forwarded-For": f"203.0.113.{attempt}"},
        )
        statuses.append(res.status_code)

    # Rotating the header must not buy more than the single per-IP budget
    # (the two signups above spend from the same budget), and once it is
    # spent, nothing later is allowed through again.
    first_denial = statuses.index(429)
    assert statuses[:first_denial] == [401] * first_denial
    assert statuses.count(401) <= 10
    assert statuses[first_denial:] == [429] * (len(statuses) - first_denial)


async def test_a_legacy_session_with_no_owner_is_service_only(
    client: AsyncClient, catalogue: None
) -> None:
    """A run created by the service key is not inherited by a new account."""
    created = await client.post(
        "/api/research/start", json={"question": QUESTION}, headers=SERVICE_HEADERS
    )
    assert created.status_code == 201
    session_id = created.json()["id"]

    account = await signup(client)
    headers = bearer(account["token"])
    assert (
        await client.get(f"/api/research/{session_id}", headers=headers)
    ).status_code == 404
    assert (await client.get("/api/sessions", headers=headers)).json()["total"] == 0
