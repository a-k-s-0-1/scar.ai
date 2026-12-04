"""Signup, login, bearer-token lifecycle and the one-time starter pack."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    WeakPasswordError,
)
from app.config import get_settings
from app.database.models import Account, AuthSession, User
from app.services.auth.passwords import (
    dummy_password_hash,
    hash_password,
    verify_password,
)
from app.services.billing.credits import get_balances, grant_credits
from app.services.billing.packages import STARTER_PACKAGE_CODE

settings = get_settings()

TOKEN_BYTES = 32


def normalize_email(email: str) -> str:
    """The stored form of an address: stripped and lowercased."""
    return email.strip().lower()


def hash_token(token: str) -> str:
    """The SHA-256 hex digest stored in place of a token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def as_utc(value: datetime) -> datetime:
    """SQLite stores ``DateTime(timezone=True)`` without an offset."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def starter_grants() -> dict[str, int]:
    """What the free starter pack contains, from settings."""
    return {
        "basic": settings.STARTER_PACK_BASIC,
        "standard": settings.STARTER_PACK_STANDARD,
        "deep": settings.STARTER_PACK_DEEP,
    }


async def issue_token(db: AsyncSession, account: Account) -> tuple[str, datetime]:
    """Create a bearer token and return it with its expiry.

    Only the hash is stored, so the token itself exists exactly twice: in this
    response and in the browser that keeps it.
    """
    token = secrets.token_urlsafe(TOKEN_BYTES)
    expires_at = datetime.now(UTC) + timedelta(days=settings.AUTH_SESSION_TTL_DAYS)
    db.add(
        AuthSession(
            account_id=account.id,
            token_hash=hash_token(token),
            expires_at=expires_at,
        )
    )
    await db.flush()
    return token, expires_at


async def resolve_token(db: AsyncSession, token: str) -> Account | None:
    """Return the account a live token belongs to, or ``None``.

    Expiry and revocation are checked on every request rather than by a
    scheduled sweeper: a token that should have stopped working must not keep
    working because a background job has not run yet.
    """
    record = await db.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_token(token))
    )
    if record is None or record.revoked_at is not None:
        return None
    if as_utc(record.expires_at) <= datetime.now(UTC):
        return None
    account = await db.get(Account, record.account_id)
    if account is None or not account.is_active:
        return None
    return account


async def revoke_token(db: AsyncSession, token: str) -> bool:
    """Mark a token revoked so it stops resolving. Idempotent."""
    record = await db.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_token(token))
    )
    if record is None:
        return False
    if record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
        await db.flush()
    return True


async def get_account_by_email(db: AsyncSession, email: str) -> Account | None:
    return await db.scalar(
        select(Account).where(Account.email == normalize_email(email))
    )


async def signup(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    display_name: str | None = None,
) -> tuple[Account, str, datetime]:
    """Create the principal, its credentials, the starter pack and a token."""
    if len(password) < settings.AUTH_PASSWORD_MIN_LENGTH:
        raise WeakPasswordError(settings.AUTH_PASSWORD_MIN_LENGTH)

    if await get_account_by_email(db, email) is not None:
        raise EmailAlreadyRegisteredError()

    # The legacy principal row keeps a random, inert api_key: only the
    # configured service key authenticates as it.
    user = User(api_key=f"acct_{secrets.token_hex(24)}")
    db.add(user)
    await db.flush()

    account = Account(
        user_id=user.id,
        email=normalize_email(email),
        password_hash=hash_password(password),
        display_name=(display_name or "").strip() or None,
        is_active=True,
    )
    db.add(account)
    try:
        await db.flush()
    except IntegrityError as exc:
        # Two signups raced on the same address and the unique index won.
        raise EmailAlreadyRegisteredError() from exc

    await grant_credits(
        db,
        account_id=account.id,
        grants=starter_grants(),
        kind="starter",
        package_code=STARTER_PACKAGE_CODE,
    )
    account.starter_pack_granted_at = datetime.now(UTC)
    await db.flush()

    token, expires_at = await issue_token(db, account)
    return account, token, expires_at


async def login(
    db: AsyncSession, *, email: str, password: str
) -> tuple[Account, str, datetime]:
    """Verify a password and issue a token, or raise one generic 401."""
    account = await get_account_by_email(db, email)
    if account is None:
        # Verify against a real hash anyway: an unknown email must not be
        # measurably faster than a wrong password.
        verify_password(password, dummy_password_hash())
        raise InvalidCredentialsError()
    if not verify_password(password, account.password_hash):
        raise InvalidCredentialsError()
    if not account.is_active:
        raise InvalidCredentialsError()
    token, expires_at = await issue_token(db, account)
    return account, token, expires_at


async def account_snapshot(db: AsyncSession, account: Account) -> dict[str, Any]:
    """The shape the auth responses and ``/api/auth/me`` share."""
    return {
        "id": account.id,
        "email": account.email,
        "display_name": account.display_name,
        "is_active": account.is_active,
        "starter_pack_granted": account.starter_pack_granted_at is not None,
        "balances": await get_balances(db, account.id),
        "created_at": account.created_at,
    }
