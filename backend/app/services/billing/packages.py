"""The package catalogue, its valuation, and the idempotent seed.

Every price and credit count lives in one place. Packages are stored in the
database so a purchase can keep a snapshot of what it bought, and the two
derived numbers (unit value, saving) are computed from the configured unit
prices instead of being stored, so they cannot drift from them.
"""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.models import Package, utc_now

settings = get_settings()

STARTER_PACKAGE_CODE = "starter"

#: (code, name, kind, price in paise, basic, standard, deep, sort order)
CATALOGUE: tuple[tuple[str, str, str, int, int, int, int, int], ...] = (
    ("starter", "Starter pack", "starter", 0, 3, 1, 1, 0),
    ("pack_11", "Research pack", "paid", 1100, 5, 3, 2, 10),
    ("pack_25", "Research pack 25", "paid", 2500, 10, 5, 3, 20),
    ("pack_45", "Research pack 45", "paid", 4500, 20, 10, 6, 30),
    ("pack_80", "Research pack 80", "paid", 8000, 40, 20, 12, 40),
)


def unit_prices() -> dict[str, int]:
    """Configured price of one credit at each depth, in paise."""
    return {
        "basic": settings.CREDIT_UNIT_PRICE_PAISE_BASIC,
        "standard": settings.CREDIT_UNIT_PRICE_PAISE_STANDARD,
        "deep": settings.CREDIT_UNIT_PRICE_PAISE_DEEP,
    }


def credits_of(package: Package) -> dict[str, int]:
    """The per-depth credits one package grants."""
    return {
        "basic": package.credits_basic,
        "standard": package.credits_standard,
        "deep": package.credits_deep,
    }


def value_paise(package: Package) -> int:
    """What the credits in a package are worth at the unit prices."""
    prices = unit_prices()
    return sum(prices[bucket] * amount for bucket, amount in credits_of(package).items())


def savings_paise(package: Package) -> int:
    """How much cheaper the package is than buying those credits one by one."""
    return max(0, value_paise(package) - package.price_paise)


def package_payload(package: Package) -> dict[str, Any]:
    """The public shape of one catalogue entry (never the ORM row)."""
    value = value_paise(package)
    saving = savings_paise(package)
    return {
        "code": package.code,
        "name": package.name,
        "kind": package.kind,
        "price_paise": package.price_paise,
        "currency": package.currency,
        "credits": credits_of(package),
        "value_paise": value,
        "saving_paise": saving,
        "saving_percent": round(100 * saving / value, 1) if value else 0.0,
        # The starter pack is granted once at signup; it is never purchased.
        "purchasable": package.kind == "paid" and package.active,
    }


def catalogue_payload(packages: list[Package]) -> list[dict[str, Any]]:
    return [package_payload(package) for package in packages]


async def list_packages(
    db: AsyncSession, *, include_inactive: bool = False
) -> list[Package]:
    """The catalogue, cheapest first."""
    stmt = select(Package).order_by(Package.sort_order)
    if not include_inactive:
        stmt = stmt.where(Package.active.is_(True))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_package(db: AsyncSession, code: str) -> Package | None:
    return await db.scalar(select(Package).where(Package.code == code))


async def ensure_package_catalog(db: AsyncSession) -> int:
    """Insert any missing catalogue row; leave existing rows untouched.

    Idempotent and safe on every start: an operator's edit to a row (a changed
    price, an inactive pack) is never overwritten by a redeploy. Runs after
    ``prepare_database`` in every environment, so a development database built
    by ``create_all`` gets the rows too.
    """
    existing = set(
        (await db.execute(select(Package.code))).scalars().all()
    )
    created = 0
    for code, name, kind, price, basic, standard, deep, order in CATALOGUE:
        if code in existing:
            continue
        db.add(
            Package(
                code=code,
                name=name,
                kind=kind,
                price_paise=price,
                currency=settings.PAYMENT_CURRENCY,
                credits_basic=basic,
                credits_standard=standard,
                credits_deep=deep,
                active=True,
                sort_order=order,
                created_at=utc_now(),
            )
        )
        created += 1
    if created:
        await db.commit()
    return created
