"""Ownership on the evaluation surface.

The dataset endpoints were written as operator tools: they built the dataset from
every recorded transition and accepted any policy id. These tests pin the boundary:
an account reads and trains only its own runs, cannot activate another owner's
policy, and the service key keeps the cross-owner view.
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Account, User
from app.database.repository import PolicyRepository, SessionRepository
from app.services.billing.packages import ensure_package_catalog
from app.services.rl import TabularPolicy
from tests.conftest import make_state, make_transition

pytestmark = pytest.mark.asyncio

SERVICE_HEADERS = {"X-API-Key": "dev_api_key_jev_ikf_2026"}
PASSWORD = "correct horse battery"


@pytest_asyncio.fixture(autouse=True)
async def catalogue(db_session: AsyncSession) -> None:
    await ensure_package_catalog(db_session)


async def _signup(client: AsyncClient, email: str) -> dict[str, str]:
    response = await client.post(
        "/api/auth/signup", json={"email": email, "password": PASSWORD}
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def _principal(db: AsyncSession, email: str) -> str:
    account = await db.scalar(select(Account).where(Account.email == email))
    assert account is not None
    return account.user_id


async def _session(db: AsyncSession, user_id: str, question: str) -> str:
    session = await SessionRepository(db).create(
        question=question, depth="shallow", user_id=user_id
    )
    await db.commit()
    return session.id


async def _trajectory(db: AsyncSession, session_id: str, count: int) -> None:
    from app.database.repository import TransitionRepository

    repo = TransitionRepository(db)
    for index in range(count):
        before = make_state(
            session_id=session_id, iteration=index, coverage=0.3 + index * 0.1
        )
        after = make_state(
            session_id=session_id,
            iteration=index + 1,
            coverage=0.35 + index * 0.1,
            previous_action="SEARCH",
        )
        await repo.upsert(
            session_id=session_id,
            iteration=index + 1,
            state_before=before.to_dict(),
            state_after=after.to_dict(),
            action_type="SEARCH",
            action_parameters={"query": f"q{index}"},
            observation={"sources_added": 1, "claims_added": 1},
            reward=1.0,
            information_gain=0.4,
            coverage_before=before.coverage,
            coverage_after=after.coverage,
            sources_added=1,
            claims_added=1,
            execution_time=5.0,
            policy_source="JEV",
            done=index == count - 1,
            state_hash=after.state_hash(),
            state_bytes=after.state_size(),
        )
    await db.commit()


async def _user_policy(db: AsyncSession, owner_user_id: str) -> str:
    record = await PolicyRepository(db).create(
        name=f"policy-{owner_user_id[:6]}",
        algorithm="tabular",
        payload=TabularPolicy.train(
            [make_transition(1, action="VERIFY", reward=2.0, done=True)], min_samples=1
        ).to_dict(),
        samples=1,
        sessions=1,
        scope="user",
        owner_user_id=owner_user_id,
    )
    await db.commit()
    return record.id


async def _two_accounts(client: AsyncClient, db: AsyncSession):
    alice_headers = await _signup(client, "alice@example.com")
    bob_headers = await _signup(client, "bob@example.com")
    alice_id = await _principal(db, "alice@example.com")
    bob_id = await _principal(db, "bob@example.com")
    return alice_headers, alice_id, bob_headers, bob_id


async def test_dataset_reads_are_scoped_to_the_caller(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    alice_headers, alice_id, _, bob_id = await _two_accounts(client, db_session)
    alice_session = await _session(db_session, alice_id, "Alice's question")
    bob_session = await _session(db_session, bob_id, "Bob's question")
    await _trajectory(db_session, alice_session, 2)
    await _trajectory(db_session, bob_session, 3)

    dataset = await client.get("/api/evaluation/dataset", headers=alice_headers)
    assert dataset.status_code == 200
    assert dataset.json()["session_ids"] == [alice_session]
    assert dataset.json()["transitions"] == 2

    exported = await client.get("/api/evaluation/dataset/export", headers=alice_headers)
    lines = [line for line in exported.text.splitlines() if line]
    assert len(lines) == 2

    stats = await client.get("/api/evaluation/dataset/stats", headers=alice_headers)
    assert stats.json()["recorded_transitions"] == 2
    assert stats.json()["sessions_with_transitions"] == 1

    # The service identity keeps the operator's global view.
    everything = await client.get("/api/evaluation/dataset", headers=SERVICE_HEADERS)
    assert sorted(everything.json()["session_ids"]) == sorted(
        [alice_session, bob_session]
    )


async def test_training_and_evaluation_are_scoped_to_the_caller(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    alice_headers, alice_id, _, bob_id = await _two_accounts(client, db_session)
    alice_session = await _session(db_session, alice_id, "Alice's question")
    bob_session = await _session(db_session, bob_id, "Bob's question")
    await _trajectory(db_session, alice_session, 2)
    await _trajectory(db_session, bob_session, 3)

    built = await client.post(
        "/api/evaluation/dataset/build",
        headers=alice_headers,
        json={"train": True, "activate": True, "policy_name": "alice-model"},
    )
    assert built.status_code == 200, built.text
    payload = built.json()
    assert payload["dataset"]["transitions"] == 2
    assert payload["policy"]["scope"] == "user"
    assert payload["policy"]["owner_user_id"] == alice_id

    run = await client.post(
        "/api/evaluation/run", headers=alice_headers, json={"policy": "jev"}
    )
    assert run.status_code == 200
    assert run.json()["dataset_size"] == 2


async def test_an_account_cannot_activate_another_owners_policy(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    alice_headers, alice_id, _, bob_id = await _two_accounts(client, db_session)
    bob_policy = await _user_policy(db_session, bob_id)

    refused = await client.post(
        f"/api/evaluation/policies/{bob_policy}/activate", headers=alice_headers
    )
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "EvaluationOptionsError"
    assert await db_session.get(User, bob_id) is not None
    stored = await PolicyRepository(db_session).get_by_id(bob_policy)
    assert stored is not None and stored.active is False

    own_policy = await _user_policy(db_session, alice_id)
    activated = await client.post(
        f"/api/evaluation/policies/{own_policy}/activate", headers=alice_headers
    )
    assert activated.status_code == 200
    assert activated.json()["policy"]["active"] is True

    # The operator may switch the shared model.
    shared = await PolicyRepository(db_session).create(
        name="shared-model",
        algorithm="tabular",
        payload=TabularPolicy.train(
            [make_transition(1, action="VERIFY", reward=2.0, done=True)], min_samples=1
        ).to_dict(),
        active=False,
    )
    await db_session.commit()
    operator = await client.post(
        f"/api/evaluation/policies/{shared.id}/activate", headers=SERVICE_HEADERS
    )
    assert operator.status_code == 200
    assert operator.json()["policy"]["active"] is True
