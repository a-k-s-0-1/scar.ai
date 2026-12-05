"""Atomic per-depth credit ledger.

A credit is spent by one conditional ``UPDATE ... WHERE balance > 0``, so the
check and the decrement cannot interleave with another request: two starts
racing on the last credit produce one success and one ``None``, never a
negative balance. Every change also writes a ledger row, so a balance can
always be reconstructed and explained.
"""

from collections.abc import Mapping
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import CreditBalance, CreditTransaction, utc_now

CREDIT_BUCKETS: tuple[str, ...] = ("basic", "standard", "deep")

#: A research depth spends a credit at the same name, except ``shallow``: the
#: cheap tier spends a basic credit, which is the pack column the UI shows.
RESEARCH_DEPTH_TO_BUCKET: dict[str, str] = {
    "shallow": "basic",
    "basic": "basic",
    "standard": "standard",
    "deep": "deep",
}


def bucket_for_research_depth(depth: str) -> str:
    """Return the credit bucket a research depth spends from."""
    return RESEARCH_DEPTH_TO_BUCKET.get(depth, "standard")


async def get_balances(db: AsyncSession, account_id: str) -> dict[str, int]:
    """Return the zero-filled balance of every bucket for one account."""
    rows = (
        await db.execute(
            select(CreditBalance).where(CreditBalance.account_id == account_id)
        )
    ).scalars().all()
    balances = {bucket: 0 for bucket in CREDIT_BUCKETS}
    for row in rows:
        if row.depth in balances:
            balances[row.depth] = row.balance
    return balances


async def _balance_row(
    db: AsyncSession, account_id: str, bucket: str
) -> CreditBalance:
    """Load a balance row, creating it at zero when the account has none yet."""
    row = await db.get(CreditBalance, (account_id, bucket))
    if row is None:
        row = CreditBalance(account_id=account_id, depth=bucket, balance=0)
        db.add(row)
        await db.flush()
    return row


async def grant_credits(
    db: AsyncSession,
    *,
    account_id: str,
    grants: Mapping[str, int],
    kind: str,
    package_code: str | None = None,
    reference: str | None = None,
) -> dict[str, int]:
    """Add credits to every named bucket and record one ledger row each."""
    balances: dict[str, int] = {}
    for bucket, amount in grants.items():
        if amount <= 0 or bucket not in CREDIT_BUCKETS:
            continue
        row = await _balance_row(db, account_id, bucket)
        row.balance = row.balance + amount
        row.updated_at = utc_now()
        await db.flush()
        db.add(
            CreditTransaction(
                account_id=account_id,
                depth=bucket,
                amount=amount,
                kind=kind,
                balance_after=row.balance,
                package_code=package_code,
                reference=reference,
            )
        )
        balances[bucket] = row.balance
    await db.flush()
    return balances


async def consume_credit(
    db: AsyncSession,
    *,
    account_id: str,
    depth: str,
    reference: str | None = None,
) -> int | None:
    """Spend one credit at ``depth``; ``None`` when that bucket is empty.

    ``reference`` ties the ledger row to the research session it paid for,
    so the credit can be returned if that run fails.
    """
    bucket = bucket_for_research_depth(depth)
    result = await db.execute(
        update(CreditBalance)
        .where(
            CreditBalance.account_id == account_id,
            CreditBalance.depth == bucket,
            CreditBalance.balance > 0,
        )
        .values(balance=CreditBalance.balance - 1, updated_at=utc_now())
    )
    # ``execute`` is annotated as returning Result, which has no rowcount; an
    # UPDATE always yields a CursorResult at runtime.
    if cast(CursorResult[Any], result).rowcount != 1:
        return None

    balance_after = await db.scalar(
        select(CreditBalance.balance).where(
            CreditBalance.account_id == account_id,
            CreditBalance.depth == bucket,
        )
    )
    if balance_after is None:  # pragma: no cover - the row was just updated
        return None
    db.add(
        CreditTransaction(
            account_id=account_id,
            depth=bucket,
            amount=-1,
            kind="consume",
            balance_after=balance_after,
            reference=reference,
        )
    )
    await db.flush()
    return balance_after


async def refund_credit(db: AsyncSession, *, reference: str) -> bool:
    """Return the credit spent under ``reference`` to its bucket, once.

    A no-op (returning ``False``) when nothing was spent under that
    reference or it has already been refunded. The caller commits.
    """
    spent = (
        await db.execute(
            select(CreditTransaction).where(
                CreditTransaction.reference == reference,
                CreditTransaction.kind == "consume",
            )
        )
    ).scalars().first()
    if spent is None:
        return False
    already = await db.scalar(
        select(CreditTransaction.id).where(
            CreditTransaction.reference == reference,
            CreditTransaction.kind == "refund",
        )
    )
    if already is not None:
        return False
    await grant_credits(
        db,
        account_id=spent.account_id,
        grants={spent.depth: 1},
        kind="refund",
        reference=reference,
    )
    return True
