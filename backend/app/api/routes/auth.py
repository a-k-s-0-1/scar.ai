"""Account signup, login, logout and ``/me``.

Signup and login are the only unauthenticated account endpoints, so they are
the only ones rate-limited per client IP: everything else needs the token they
return.
"""

from fastapi import APIRouter, Request, status

from app.api.dependencies import AccountUser, DbSession
from app.api.rate_limit import enforce_rate_limit
from app.api.schemas.auth import (
    AccountModel,
    AuthResponse,
    LoginRequest,
    SignupRequest,
)
from app.config import get_settings
from app.services.auth import service as auth_service

router = APIRouter(prefix="/api/auth", tags=["Accounts"])

settings = get_settings()


def _client_ip(request: Request) -> str:
    """The caller's address, for rate limiting only.

    ``X-Forwarded-For`` is client-supplied, so trusting it unconditionally
    would let one caller rotate the header and never hit the auth limit. It is
    read only when the deployment sits behind a proxy that sets it
    (``TRUST_FORWARDED_FOR``); otherwise the socket address is used.
    """
    if settings.TRUST_FORWARDED_FOR:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post(
    "/signup",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account and grant the one-time starter pack",
)
async def signup(
    payload: SignupRequest, request: Request, db: DbSession
) -> AuthResponse:
    """Create the account, its 3/1/1 starter pack and a login token."""
    enforce_rate_limit(
        "auth",
        _client_ip(request),
        settings.HTTP_RATE_LIMIT_AUTH_PER_MINUTE,
        context={"endpoint": "POST /api/auth/signup"},
    )

    account, token, expires_at = await auth_service.signup(
        db,
        email=payload.email,
        password=payload.password,
        display_name=payload.display_name,
    )
    snapshot = await auth_service.account_snapshot(db, account)
    await db.commit()

    return AuthResponse(
        token=token,
        expires_at=expires_at,
        account=AccountModel(**snapshot),
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    summary="Sign in and receive a bearer token",
)
async def login(
    payload: LoginRequest, request: Request, db: DbSession
) -> AuthResponse:
    """Verify the password and issue a token, or a generic 401."""
    enforce_rate_limit(
        "auth",
        _client_ip(request),
        settings.HTTP_RATE_LIMIT_AUTH_PER_MINUTE,
        context={"endpoint": "POST /api/auth/login"},
    )

    account, token, expires_at = await auth_service.login(
        db, email=payload.email, password=payload.password
    )
    snapshot = await auth_service.account_snapshot(db, account)
    await db.commit()

    return AuthResponse(
        token=token,
        expires_at=expires_at,
        account=AccountModel(**snapshot),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke the token this request was made with",
)
async def logout(auth: AccountUser, db: DbSession) -> None:
    """Revoke exactly the token presented, never every session of the account."""
    if auth.token:
        await auth_service.revoke_token(db, auth.token)
        await db.commit()


@router.get(
    "/me",
    response_model=AccountModel,
    summary="The signed-in account, its balances and starter status",
)
async def me(auth: AccountUser, db: DbSession) -> AccountModel:
    """What the console reads on load to restore the account menu."""
    assert auth.account is not None  # AccountUser guarantees it
    return AccountModel(**await auth_service.account_snapshot(db, auth.account))
