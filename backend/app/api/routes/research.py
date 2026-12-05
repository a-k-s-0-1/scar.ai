"""Research orchestration API endpoints and WebSocket progression handler."""

import secrets
from typing import NoReturn

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.api.dependencies import (
    AuthContext,
    CurrentUser,
    DbSession,
    load_authorized_session,
    owns_session,
)
from app.api.errors import (
    InsufficientCreditsError,
    InvalidQuestionError,
    SynthesisNotRetryableError,
)
from app.api.rate_limit import enforce_rate_limit
from app.api.routes.session_payload import build_session_response
from app.api.schemas.research import (
    ResearchQuestionInput,
    ResearchSessionResponse,
    RetrySynthesisResponse,
    SessionEventItem,
    SessionEventsResponse,
    StopSessionResponse,
)
from app.config import Settings, get_settings
from app.database.models import ResearchSession
from app.database.repository import SessionEventRepository
from app.database.session import async_session_maker
from app.services.auth import service as auth_service
from app.services.billing.credits import consume_credit
from app.services.billing.packages import (
    catalogue_payload,
    list_packages,
    unit_prices,
)
from app.services.report_generator import (
    MAX_SYNTHESIS_RETRIES,
    ReportGenerator,
    synthesis_lock,
)
from app.services.research_orchestrator import launch_research_task
from app.services.session_manager import SessionManager
from app.utils.logger import logger
from app.utils.validators import validate_question
from app.ws.managers import ws_manager

router = APIRouter(prefix="/api/research", tags=["Research"])

settings = get_settings()


async def _require_packs(db: DbSession, payload: ResearchQuestionInput) -> NoReturn:
    """Refuse a start with no credit at the chosen depth, offering the packs."""
    catalogue = catalogue_payload(await list_packages(db))
    raise InsufficientCreditsError(payload.depth, catalogue, unit_prices())


@router.post(
    "/start",
    response_model=ResearchSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start a new research investigation",
)
async def start_research(
    payload: ResearchQuestionInput,
    db: DbSession,
    auth: CurrentUser,
) -> ResearchSessionResponse:
    """Validate the question, spend a credit, and start the research loop.

    A signed-in account spends exactly one credit at the chosen depth. With
    none left it is offered the credit packs. The service identity is exempt:
    it spends no credit, which keeps the CLI and the test suite working as
    before.
    """
    enforce_rate_limit(
        "research:start",
        auth.identifier,
        settings.HTTP_RATE_LIMIT_STARTS_PER_MINUTE,
        context={"endpoint": "POST /api/research/start"},
    )

    is_valid, reason = validate_question(payload.question)
    if not is_valid:
        raise InvalidQuestionError(reason)

    # Read the identity now: a rollback below would expire these attributes,
    # and touching an expired object is lazy IO outside the event loop.
    user_id = auth.user_id
    account_id = None if auth.account is None else auth.account.id

    session = await SessionManager.create_session(
        question=payload.question,
        depth=payload.depth,
        db=db,
        domain=payload.domain,
        geographic_scope=payload.geographic_scope,
        time_range=payload.time_range,
        max_research_time_minutes=payload.max_research_time_minutes,
        min_sources_required=payload.min_sources_required,
        output_format=payload.output_format,
        user_id=user_id,
    )

    if account_id is not None:
        balance = await consume_credit(
            db,
            account_id=account_id,
            depth=payload.depth,
            reference=session.id,
        )
        if balance is None:
            # No credit at this depth. Drop the provisional session first, so
            # a research that never started is not left in the history.
            await db.rollback()
            await _require_packs(db, payload)

    await db.commit()

    # Launch background task
    launch_research_task(session.id)

    return await build_session_response(session, db)


@router.get(
    "/{session_id}",
    response_model=ResearchSessionResponse,
    summary="Get current state and metadata of a research session",
)
async def get_research_session(
    session_id: str,
    db: DbSession,
    auth: CurrentUser,
) -> ResearchSessionResponse:
    """Retrieve session status, metrics, and summary data."""
    enforce_rate_limit(
        "research:read",
        auth.identifier,
        settings.HTTP_RATE_LIMIT_REQUESTS_PER_MINUTE,
        context={"session_id": session_id},
    )

    session = await load_authorized_session(db, session_id, auth)
    return await build_session_response(session, db)


@router.post(
    "/{session_id}/stop",
    response_model=StopSessionResponse,
    summary="Halt a running research session",
)
async def stop_research_session(
    session_id: str,
    db: DbSession,
    auth: CurrentUser,
) -> StopSessionResponse:
    """Manually halt an active research loop."""
    enforce_rate_limit(
        "research:stop",
        auth.identifier,
        settings.HTTP_RATE_LIMIT_REQUESTS_PER_MINUTE,
        context={"session_id": session_id},
    )

    await load_authorized_session(db, session_id, auth)

    await SessionManager.stop_session(session_id, db)
    await db.commit()
    await ws_manager.broadcast(session_id, {"type": "stopped", "by": "user"})

    return StopSessionResponse(
        session_id=session_id,
        status="stopped",
        message="Session successfully stopped by user request.",
    )


@router.post(
    "/{session_id}/retry-synthesis",
    response_model=RetrySynthesisResponse,
    summary="Re-run report synthesis without new web research",
)
async def retry_report_synthesis(
    session_id: str,
    db: DbSession,
    auth: CurrentUser,
) -> RetrySynthesisResponse:
    """Spend one more model pass on the evidence already gathered.

    Synthesis is the one step that degrades silently: when a provider rate limits
    mid-run the report still compiles, but from the rule-based fallback. This
    re-runs only that step against the stored claims and sources, so a finished
    investigation can be recovered without paying for the research again.
    """
    enforce_rate_limit(
        "research:retry_synthesis",
        auth.identifier,
        settings.HTTP_RATE_LIMIT_REQUESTS_PER_MINUTE,
        context={"session_id": session_id},
    )

    session = await load_authorized_session(db, session_id, auth)

    # Everything that reads or advances the attempt count happens under the
    # session's lock, so a double submit cannot buy two model calls for one
    # recorded attempt or slip past the retry cap on a stale count.
    async with synthesis_lock(session_id):
        session = await load_authorized_session(db, session_id, auth)
        # Sessions do not expire attributes on commit, so a retry that finished
        # while this one waited on the lock is only visible after an explicit read.
        await db.refresh(session)

        if session.status in ("initializing", "running", "pending"):
            raise SynthesisNotRetryableError(
                session_id, "the run is still in progress"
            )
        if not session.report_data:
            raise SynthesisNotRetryableError(
                session_id, "no report has been generated yet"
            )

        previous_retries = int(
            (session.report_data.get("metadata") or {}).get("retry_count") or 0
        )
        if previous_retries >= MAX_SYNTHESIS_RETRIES:
            raise SynthesisNotRetryableError(
                session_id,
                f"the retry limit of {MAX_SYNTHESIS_RETRIES} has been reached",
            )

        retry_count = previous_retries + 1
        report = await ReportGenerator(session_id).generate_report(
            db=db, retry_count=retry_count, mark_completed=False
        )
        await db.commit()

    synthesis = str(report.get("metadata", {}).get("synthesis", "fallback"))
    await ws_manager.broadcast(
        session_id,
        {
            "type": "synthesis_regenerated",
            "report_ready": True,
            "synthesis": synthesis,
            "retry_count": retry_count,
        },
    )

    return RetrySynthesisResponse(
        session_id=session_id,
        status="regenerated",
        synthesis=synthesis,
        retry_count=retry_count,
        max_retries=MAX_SYNTHESIS_RETRIES,
        report_data=report,
    )


@router.get(
    "/{session_id}/events",
    response_model=SessionEventsResponse,
    summary="Replay the persisted event timeline of a session",
)
async def get_session_events(
    session_id: str,
    db: DbSession,
    auth: CurrentUser,
    after_seq: int = Query(default=0, ge=0, description="Resume after this sequence"),
    limit: int = Query(default=500, ge=1, le=2000),
) -> SessionEventsResponse:
    """Return the durable progress log so finished runs can be replayed.

    Live updates only travel over the WebSocket, so this is what lets the UI show
    a completed investigation's activity instead of an empty panel.
    """
    enforce_rate_limit(
        "research:read",
        auth.identifier,
        settings.HTTP_RATE_LIMIT_REQUESTS_PER_MINUTE,
        context={"session_id": session_id},
    )

    await load_authorized_session(db, session_id, auth)

    events = await SessionEventRepository(db).list_events(
        session_id, after_seq=after_seq, limit=limit
    )

    return SessionEventsResponse(
        session_id=session_id,
        total=len(events),
        latest_seq=events[-1].seq if events else after_seq,
        events=[
            SessionEventItem(
                seq=event.seq,
                type=event.event_type,
                iteration=event.iteration,
                payload=event.payload,
                created_at=event.created_at,
            )
            for event in events
        ],
    )


async def _socket_auth(
    websocket: WebSocket, settings: Settings
) -> AuthContext | None:
    """Resolve a socket's credential from its query parameters.

    Sockets cannot set headers, so the credential travels as ``?token=`` (an
    account bearer token) or ``?api_key=`` (the deployment's service key).
    ``None`` means the credential did not verify and the socket must close.
    """
    token = websocket.query_params.get("token", "")
    if token:
        async with async_session_maker() as ws_db:
            account = await auth_service.resolve_token(ws_db, token)
        if account is None:
            return None
        return AuthContext(account=account, token=token)

    provided_key = websocket.query_params.get("api_key", "")
    # An unconfigured key must fail closed here: an empty string would otherwise
    # make the comparison a no-op and open every session to anyone.
    if not settings.API_KEY or not secrets.compare_digest(
        provided_key, settings.API_KEY
    ):
        return None
    return AuthContext(account=None)


@router.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str) -> None:
    """Stream live iteration updates and findings over WebSocket.

    A socket that names another account's session is refused before
    acceptance, otherwise anyone could subscribe to a stranger's live stream. A
    session id that does not exist still opens, because the stream then simply
    carries no data.
    """
    settings = get_settings()
    auth = await _socket_auth(websocket, settings)
    if auth is None:
        logger.warning(
            f"Rejected unauthenticated WebSocket subscription for session {session_id}."
        )
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    if not auth.is_service:
        async with async_session_maker() as ws_db:
            session = await ws_db.get(ResearchSession, session_id)
        if session is not None and not owns_session(session, auth):
            logger.warning(
                f"Rejected WebSocket subscription to another account's session "
                f"{session_id}."
            )
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

    await ws_manager.connect(websocket, session_id)
    try:
        while True:
            # Keep connection alive; clients can send ping/pong
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, session_id)
    except Exception as e:
        logger.warning(f"WebSocket connection error: {e}")
        ws_manager.disconnect(websocket, session_id)
