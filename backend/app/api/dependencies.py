"""FastAPI dependency injection utilities.

Two identities reach the API. A browser carries an account bearer token, and
the configured service key (``X-API-Key``) is the deployment's own identity:
CLI callers, scripts and the test suite. One :class:`AuthContext` describes
whichever arrived, so a route says explicitly whether the service identity is
allowed instead of inferring it from a missing attribute.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Security, status
from fastapi.security.api_key import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import AuthenticationRequiredError, SessionNotFoundError
from app.config import DEV_DEFAULT_API_KEY, Settings, get_settings
from app.database.models import Account, ResearchSession
from app.database.session import get_db
from app.services.auth import service as auth_service

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

# Type aliases for clean endpoint dependency injection. Declared before every
# function that annotates with them: annotations are evaluated at definition time.
DbSession = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@dataclass(frozen=True)
class AuthContext:
    """Who is calling: a signed-in account, or the service identity."""

    account: Account | None
    #: The raw bearer token, so logout can revoke exactly this session.
    token: str | None = None

    @property
    def is_service(self) -> bool:
        return self.account is None

    @property
    def user_id(self) -> str | None:
        """The legacy ``users`` id that owns this account's research."""
        return None if self.account is None else self.account.user_id

    @property
    def identifier(self) -> str:
        """Rate-limit identity: the account, or the service principal."""
        return "service" if self.account is None else f"account:{self.account.id}"


def verify_service_key(settings: Settings, api_key: str | None) -> str:
    """Validate an ``X-API-Key`` header against the configured service key.

    Development tolerates the shipped default key (and a missing header) so a
    fresh clone runs with no setup. Any other environment enforces the key
    exactly, so an unconfigured deployment cannot serve unauthenticated
    requests; ``Settings`` additionally refuses to start outside development
    with an empty or default key.
    """
    if settings.ENVIRONMENT == "development" and (
        not settings.API_KEY or settings.API_KEY == DEV_DEFAULT_API_KEY
    ):
        return api_key or "dev_key"

    if not api_key or api_key != settings.API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key header.",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    return api_key


async def resolve_auth(
    *,
    settings: Settings,
    db: AsyncSession,
    authorization: str | None,
    api_key: str | None,
) -> AuthContext:
    """Resolve a bearer token, or fall back to the service key."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        if not token:
            raise AuthenticationRequiredError()
        account = await auth_service.resolve_token(db, token)
        if account is None:
            raise AuthenticationRequiredError(
                "Your session has expired. Please sign in again."
            )
        return AuthContext(account=account, token=token)
    verify_service_key(settings, api_key)
    return AuthContext(account=None)


async def current_user(
    db: DbSession,
    settings: AppSettings,
    authorization: Annotated[str | None, Header()] = None,
    api_key: Annotated[str | None, Security(api_key_header)] = None,
) -> AuthContext:
    """Accept an account token or the service key."""
    return await resolve_auth(
        settings=settings,
        db=db,
        authorization=authorization,
        api_key=api_key,
    )


async def account_user(
    auth: Annotated[AuthContext, Depends(current_user)],
) -> AuthContext:
    """Require a signed-in account: the service identity gets a 401."""
    if auth.account is None:
        raise AuthenticationRequiredError()
    return auth


CurrentUser = Annotated[AuthContext, Depends(current_user)]
AccountUser = Annotated[AuthContext, Depends(account_user)]
#: Kept for callers that only ever want the service key.
ApiKeyAuth = Annotated[str, Depends(verify_service_key)]


def owns_session(session: ResearchSession, auth: AuthContext) -> bool:
    """Whether ``auth`` may read ``session``.

    The service identity sees every session. An account sees its own, and a
    legacy session with no owner (``user_id`` is null) stays service-only: an
    account that guessed its id must not inherit another run's data.
    """
    if auth.is_service:
        return True
    return session.user_id is not None and session.user_id == auth.user_id


async def load_authorized_session(
    db: AsyncSession, session_id: str, auth: AuthContext
) -> ResearchSession:
    """Load a session the caller may read, or raise a 404.

    A session that belongs to another account answers exactly like one that
    does not exist, so the id space is not an oracle for other people's runs.
    """
    session = await db.scalar(
        select(ResearchSession).where(ResearchSession.id == session_id)
    )
    if session is None or not owns_session(session, auth):
        raise SessionNotFoundError(session_id)
    return session
