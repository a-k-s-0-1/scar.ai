"""Per-user long-term memory: isolation, dedupe, ownership and the API surface.

Before ownership existed, two accounts researching the same topic overwrote each
other's memory, and every account could read everyone else's knowledge. These tests
pin the boundary in both directions: an account sees exactly its own rows, the
service identity keeps the cross-owner view, and legacy ownerless rows never leak.
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Account, User
from app.services.billing.packages import ensure_package_catalog
from app.services.memory import LongTermMemory, MemoryKind, NullEmbeddings

pytestmark = pytest.mark.asyncio

TEXT = "OpenAI leads enterprise AI adoption."


@pytest_asyncio.fixture(autouse=True)
async def catalogue(db_session: AsyncSession) -> None:
    await ensure_package_catalog(db_session)


async def _user(db: AsyncSession, key: str) -> User:
    user = User(api_key=key)
    db.add(user)
    await db.flush()
    return user


async def _signup(client: AsyncClient, email: str) -> dict:
    res = await client.post(
        "/api/auth/signup",
        json={"email": email, "password": "correct horse battery"},
    )
    assert res.status_code == 201, res.text
    return res.json()


def _memory(user_id: str | None, *, all_owners: bool = False) -> LongTermMemory:
    return LongTermMemory(
        provider=NullEmbeddings(), user_id=user_id, all_owners=all_owners
    )


async def test_two_users_can_store_the_same_fact_without_overwriting(
    db_session: AsyncSession,
) -> None:
    alice = await _user(db_session, "key-alice")
    bob = await _user(db_session, "key-bob")

    stored_a = await _memory(alice.id).remember(
        MemoryKind.CONCLUSION.value, TEXT, session_id="session-a"
    )
    stored_b = await _memory(bob.id).remember(
        MemoryKind.CONCLUSION.value, TEXT, session_id="session-b"
    )

    assert stored_a is not None and stored_b is not None
    assert stored_a.id != stored_b.id

    alice_items = await _memory(alice.id).list_items()
    bob_items = await _memory(bob.id).list_items()
    assert [item["id"] for item in alice_items] == [stored_a.id]
    assert [item["id"] for item in bob_items] == [stored_b.id]

    # Re-learning the same fact only refreshes that owner's row.
    again = await _memory(alice.id).remember(MemoryKind.CONCLUSION.value, TEXT)
    assert again is not None and again.id == stored_a.id
    assert len(await _memory(alice.id).list_items()) == 1
    assert len(await _memory(bob.id).list_items()) == 1


async def test_recall_stats_and_forget_are_owner_scoped(
    db_session: AsyncSession,
) -> None:
    alice = await _user(db_session, "key-alice")
    bob = await _user(db_session, "key-bob")

    await _memory(alice.id).remember(
        MemoryKind.CONCLUSION.value, "Solar costs fell 90 percent."
    )
    await _memory(bob.id).remember(
        MemoryKind.CONCLUSION.value, "Solar costs fell 40 percent."
    )

    alice_hits = await _memory(alice.id).recall("solar costs", touch=False)
    bob_hits = await _memory(bob.id).recall("solar costs", touch=False)
    assert [hit.record.text for hit in alice_hits] == [
        "Solar costs fell 90 percent."
    ]
    assert [hit.record.text for hit in bob_hits] == [
        "Solar costs fell 40 percent."
    ]

    alice_stats = await _memory(alice.id).stats()
    assert alice_stats["total"] == 1

    bob_item = (await _memory(bob.id).list_items())[0]
    assert await _memory(alice.id).forget(bob_item["id"]) is False
    assert len(await _memory(bob.id).list_items()) == 1


async def test_legacy_ownerless_rows_are_service_only(
    db_session: AsyncSession,
) -> None:
    alice = await _user(db_session, "key-alice")
    await _memory(None).remember(MemoryKind.CONCLUSION.value, "A legacy fact.")

    assert await _memory(alice.id).list_items() == []
    # The default view for no account is the ownerless service slice.
    legacy_items = await _memory(None).list_items()
    assert [item["text"] for item in legacy_items] == ["A legacy fact."]
    assert len(await _memory(None, all_owners=True).list_items()) == 1

    # A new account's write must not adopt the ownerless row.
    await _memory(alice.id).remember(MemoryKind.CONCLUSION.value, "A legacy fact.")
    assert len(await _memory(None).list_items()) == 1
    assert len(await _memory(alice.id).list_items()) == 1
    assert len(await _memory(None, all_owners=True).list_items()) == 2


async def test_memory_api_shows_only_the_signed_in_account(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    first = await _signup(client, "alice@example.com")
    second = await _signup(client, "bob@example.com")

    alice_user_id = (
        await db_session.scalar(select(Account).where(Account.email == "alice@example.com"))
    ).user_id  # type: ignore[union-attr]
    bob_user_id = (
        await db_session.scalar(select(Account).where(Account.email == "bob@example.com"))
    ).user_id  # type: ignore[union-attr]
    await _memory(alice_user_id).remember(
        MemoryKind.CONCLUSION.value, "Alice's private conclusion."
    )
    await _memory(bob_user_id).remember(
        MemoryKind.CONCLUSION.value, "Bob's private conclusion."
    )

    alice_headers = {"Authorization": f"Bearer {first['token']}"}
    bob_headers = {"Authorization": f"Bearer {second['token']}"}

    listing = await client.get("/api/memory", headers=alice_headers)
    assert listing.status_code == 200
    texts = [item["text"] for item in listing.json()["items"]]
    assert texts == ["Alice's private conclusion."]

    bob_listing = await client.get("/api/memory", headers=bob_headers)
    assert [item["text"] for item in bob_listing.json()["items"]] == [
        "Bob's private conclusion."
    ]

    # A foreign item id answers like a missing one.
    bob_item_id = bob_listing.json()["items"][0]["id"]
    deleted = await client.delete(f"/api/memory/{bob_item_id}", headers=alice_headers)
    assert deleted.status_code == 404
    assert (
        await client.get("/api/memory", headers=bob_headers)
    ).json()["total"] == 1

    # The service identity keeps the full view so operators can audit the store.
    service = await client.get(
        "/api/memory", headers={"X-API-Key": "dev_api_key_jev_ikf_2026"}
    )
    assert service.json()["total"] == 2


async def test_accounts_are_created_with_a_linked_principal(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """Ownership uses the account's ``users`` row, which sessions already use."""
    await _signup(client, "reader@example.com")
    account = await db_session.scalar(select(Account))
    assert account is not None
    assert account.user_id
    assert await db_session.get(User, account.user_id) is not None
