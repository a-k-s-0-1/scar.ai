"""Purchase creation and the exactly-once fulfilment path.

Fulfilment is a single conditional ``UPDATE`` on ``status = 'created'``, so
whichever caller flips the row (the verify route or the webhook) is the only
one that grants the credits. A replayed webhook, a retried verify and a
simultaneous pair of both therefore pay out exactly once.
"""

from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Package, Purchase, generate_uuid, utc_now
from app.services.billing.credits import grant_credits
from app.services.billing.packages import credits_of


def purchase_payload(purchase: Purchase) -> dict[str, Any]:
    """The public shape of one purchase (never the ORM row)."""
    return {
        "id": purchase.id,
        "package_code": purchase.package_code,
        "provider": purchase.provider,
        "status": purchase.status,
        "amount_paise": purchase.amount_paise,
        "currency": purchase.currency,
        "credits": purchase.credits,
        "provider_order_id": purchase.provider_order_id,
        "created_at": purchase.created_at,
        "paid_at": purchase.paid_at,
        "failure_reason": purchase.failure_reason,
    }


def new_purchase_id() -> str:
    """The id this purchase will have, known before the gateway is called.

    Generated first so the provider's ``receipt`` names the row that is
    about to exist, which is what lets a support question connect the two.
    """
    return generate_uuid()


async def create_purchase(
    db: AsyncSession,
    *,
    account_id: str,
    package: Package,
    provider: str,
    order_id: str,
    purchase_id: str | None = None,
) -> Purchase:
    """Record the purchase before its order is created at the provider.

    Written first on purpose: if the provider call fails the row is already
    there, so the failed attempt is visible instead of leaving a mystery order
    at the gateway with nothing on this side.
    """
    purchase = Purchase(
        id=purchase_id or generate_uuid(),
        account_id=account_id,
        package_code=package.code,
        provider=provider,
        provider_order_id=order_id,
        status="created",
        amount_paise=package.price_paise,
        currency=package.currency,
        # Snapshot: what the catalogue said at checkout is what is granted,
        # whatever the catalogue says later.
        credits=credits_of(package),
    )
    db.add(purchase)
    await db.flush()
    return purchase


async def get_purchase(db: AsyncSession, purchase_id: str) -> Purchase | None:
    return await db.get(Purchase, purchase_id)


async def get_purchase_by_order_id(
    db: AsyncSession, order_id: str
) -> Purchase | None:
    return await db.scalar(
        select(Purchase).where(Purchase.provider_order_id == order_id)
    )


async def list_purchases(
    db: AsyncSession, account_id: str, *, limit: int = 50
) -> list[Purchase]:
    """A signed-in account's purchase history, newest first."""
    result = await db.execute(
        select(Purchase)
        .where(Purchase.account_id == account_id)
        .order_by(Purchase.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())


async def fulfil_purchase(
    db: AsyncSession,
    *,
    purchase: Purchase,
    payment_id: str | None,
    reference: str | None = None,
) -> bool:
    """Mark a created purchase paid and grant its credits. Exactly once.

    Returns ``False`` when the row was already paid or failed, which is what
    makes a repeated webhook a no-op instead of a second grant.
    """
    result = await db.execute(
        update(Purchase)
        .where(Purchase.id == purchase.id, Purchase.status == "created")
        .values(
            status="paid",
            paid_at=utc_now(),
            provider_payment_id=payment_id,
        )
    )
    # ``execute`` is annotated as returning Result, which has no rowcount; an
    # UPDATE always yields a CursorResult at runtime.
    if cast(CursorResult[Any], result).rowcount != 1:
        return False

    # The conditional UPDATE above bypasses the identity map, so re-read before
    # reading the snapshot back out of the object.
    await db.refresh(purchase)
    grants = {
        bucket: int(amount)
        for bucket, amount in (purchase.credits or {}).items()
    }
    await grant_credits(
        db,
        account_id=purchase.account_id,
        grants=grants,
        kind="purchase",
        package_code=purchase.package_code,
        reference=reference or purchase.id,
    )
    return True


async def fail_purchase(
    db: AsyncSession, *, purchase: Purchase, reason: str
) -> bool:
    """Mark a created purchase failed, so it can never be fulfilled later."""
    result = await db.execute(
        update(Purchase)
        .where(Purchase.id == purchase.id, Purchase.status == "created")
        .values(status="failed", failure_reason=reason, provider_payment_id=None)
    )
    return cast(CursorResult[Any], result).rowcount == 1

