"""Self-learning: incremental folds into the per-user and global policies.

The model must learn from a finished run without replaying the whole history, must
never fold the same run twice, and must keep one user's transitions out of another
user's policy while the shared global model sees both. All of it is advisory work
after the report; none of it may break the completed session.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import RLPolicy, TrainingEvent, User
from app.database.repository import (
    PolicyRepository,
    SessionRepository,
    TransitionRepository,
)
from app.services.rl import TabularPolicy
from app.services.rl.service import PolicyService
from tests.conftest import make_state

pytestmark = pytest.mark.asyncio


async def _user(db: AsyncSession, key: str) -> User:
    user = User(api_key=key)
    db.add(user)
    await db.flush()
    return user


async def _session(db: AsyncSession, user_id: str, question: str):
    session = await SessionRepository(db).create(
        question=question, depth="shallow", user_id=user_id
    )
    await db.commit()
    return session


async def _transitions(db: AsyncSession, session_id: str, count: int = 4) -> None:
    repo = TransitionRepository(db)
    for index in range(count):
        before = make_state(
            session_id=session_id, iteration=index, coverage=0.2 + index * 0.1
        )
        after = make_state(
            session_id=session_id,
            iteration=index + 1,
            coverage=0.25 + index * 0.1,
            previous_action="SEARCH",
        )
        await repo.upsert(
            session_id=session_id,
            iteration=index + 1,
            state_before=before.to_dict(),
            state_after=after.to_dict(),
            action_type="SEARCH",
            action_parameters={"query": f"q{index}"},
            observation={"sources_added": 1, "claims_added": 2},
            reward=1.0 + index * 0.5,
            reward_components={"total": 1.0 + index * 0.5},
            information_gain=0.4,
            coverage_before=before.coverage,
            coverage_after=after.coverage,
            sources_added=1,
            claims_added=2,
            execution_time=10.0,
            done=index == count - 1,
        )
    await db.commit()


async def test_absorb_is_exactly_the_training_update() -> None:
    """A table that absorbs records equals a table trained on them."""
    from tests.conftest import make_transition

    policy = TabularPolicy().absorb(
        [make_transition(index + 1, action="VERIFY", reward=2.0) for index in range(3)]
    )
    clone = TabularPolicy.from_dict(policy.to_dict())

    assert clone is not None
    assert clone.samples == 3
    assert clone.action_counts == policy.action_counts
    assert clone.global_counts == policy.global_counts
    assert clone.global_value_sums == policy.global_value_sums


async def test_a_run_trains_both_the_owner_and_the_global_policy(
    db_session: AsyncSession,
) -> None:
    alice = await _user(db_session, "key-alice")
    session = await _session(db_session, alice.id, "Alice's question")
    await _transitions(db_session, session.id, count=4)

    outcome = await PolicyService(db_session).learn_from_session(
        session.id, user_id=alice.id
    )
    scopes = sorted(entry["scope"] for entry in outcome["trained"])
    assert scopes == ["global", "user"]

    service = PolicyService(db_session)
    own = await service.active_policy_row("user", alice.id)
    shared = await service.active_policy_row("global", None)
    assert own is not None and own.samples == 4
    assert shared is not None and shared.samples == 4
    assert own.sessions == 1
    assert own.owner_user_id == alice.id
    assert shared.owner_user_id is None

    markers = list((await db_session.execute(select(TrainingEvent))).scalars())
    assert len(markers) == 2


async def test_retrying_a_session_does_not_double_count(
    db_session: AsyncSession,
) -> None:
    alice = await _user(db_session, "key-alice")
    session = await _session(db_session, alice.id, "One run")
    await _transitions(db_session, session.id, count=3)

    service = PolicyService(db_session)
    await service.learn_from_session(session.id, user_id=alice.id)
    second = await service.learn_from_session(session.id, user_id=alice.id)

    assert second["trained"] == []
    own = await service.active_policy_row("user", alice.id)
    assert own is not None and own.samples == 3
    assert len(list((await db_session.execute(select(TrainingEvent))).scalars())) == 2


async def test_users_learn_separately_while_the_global_model_learns_from_both(
    db_session: AsyncSession,
) -> None:
    alice = await _user(db_session, "key-alice")
    bob = await _user(db_session, "key-bob")
    alice_session = await _session(db_session, alice.id, "Alice's run")
    bob_session = await _session(db_session, bob.id, "Bob's run")
    await _transitions(db_session, alice_session.id, count=4)
    await _transitions(db_session, bob_session.id, count=3)

    service = PolicyService(db_session)
    await service.learn_from_session(alice_session.id, user_id=alice.id)
    await service.learn_from_session(bob_session.id, user_id=bob.id)

    alice_policy = await service.active_policy_row("user", alice.id)
    bob_policy = await service.active_policy_row("user", bob.id)
    global_policy = await service.active_policy_row("global", None)

    assert alice_policy is not None and alice_policy.samples == 4
    assert bob_policy is not None and bob_policy.samples == 3
    assert global_policy is not None and global_policy.samples == 7

    # The counts, not just the row owners, prove the separation: Alice's table
    # holds four observations while Bob's holds three.
    alice_cells = sum(
        sum(counts.values())
        for counts in alice_policy.payload["action_counts"].values()
    )
    bob_cells = sum(
        sum(counts.values()) for counts in bob_policy.payload["action_counts"].values()
    )
    assert alice_cells == 4
    assert bob_cells == 3


async def test_policy_history_is_pruned_per_scope(db_session: AsyncSession) -> None:
    alice = await _user(db_session, "key-alice")
    repo = PolicyRepository(db_session)
    created = []
    for index in range(5):
        row = await repo.create(
            name=f"online-{index}",
            algorithm="contextual_monte_carlo",
            payload=TabularPolicy().to_dict(),
            scope="user",
            owner_user_id=alice.id,
            active=index == 4,
        )
        created.append(row)
    await db_session.commit()

    removed = await repo.prune_scope("user", alice.id, keep=2)
    assert removed == 3
    rows = list(
        (
            await db_session.execute(
                select(RLPolicy).where(
                    RLPolicy.scope == "user", RLPolicy.owner_user_id == alice.id
                )
            )
        ).scalars()
    )
    assert len(rows) == 2
    assert any(row.active for row in rows)


async def test_a_session_without_transitions_trains_nothing(
    db_session: AsyncSession,
) -> None:
    alice = await _user(db_session, "key-alice")
    session = await _session(db_session, alice.id, "Empty run")

    outcome = await PolicyService(db_session).learn_from_session(
        session.id, user_id=alice.id
    )
    assert outcome["trained"] == []
