"""Session manager handling research session lifecycles."""

from datetime import datetime, UTC
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import ResearchSession
from app.database.repository import (
    ClaimRepository,
    SessionRepository,
    SourceRepository,
)
from app.services.billing.credits import refund_credit
from app.utils.logger import logger


class SessionManager:
    """Orchestrates session creation, retrieval, and status tracking."""

    @staticmethod
    async def create_session(
        question: str,
        depth: str,
        db: AsyncSession,
        domain: str | None = None,
        geographic_scope: str = "global",
        time_range: str | None = None,
        max_research_time_minutes: int = 5,
        min_sources_required: int = 10,
        output_format: str = "report",
        user_id: str | None = None,
    ) -> ResearchSession:
        """Create the session row, owned by ``user_id`` when one is given.

        The owner is the legacy ``users`` row, so the service identity (which
        has none) still creates sessions exactly as it did before.
        """
        repo = SessionRepository(db)
        session = await repo.create(
            question=question,
            depth=depth,
            domain=domain,
            geographic_scope=geographic_scope,
            time_range=time_range,
            max_research_time_minutes=max_research_time_minutes,
            min_sources_required=min_sources_required,
            output_format=output_format,
            user_id=user_id,
        )
        logger.info(f"Initialized new research session {session.id} for: '{question}'")
        return session

    @staticmethod
    async def stop_session(session_id: str, db: AsyncSession) -> ResearchSession | None:
        repo = SessionRepository(db)
        session = await repo.update_status(
            session_id, status="stopped", error_message="Stopped by user."
        )
        logger.info(f"Research session {session_id} manually stopped.")
        return session

    @staticmethod
    async def reconcile_interrupted_sessions(db: AsyncSession) -> int:
        """Mark sessions left mid-run by a previous process as interrupted.

        Research loops run as in-process background tasks, so when the server
        restarts there is no task behind a 'running' session: without this it
        would stay 'running' forever and the UI would show phantom work.
        """
        interrupted_ids = list(
            (
                await db.execute(
                    select(ResearchSession.id).where(
                        ResearchSession.status.in_(("running", "initializing"))
                    )
                )
            ).scalars()
        )
        result = await db.execute(
            update(ResearchSession)
            .where(ResearchSession.status.in_(("running", "initializing")))
            .values(
                status="error",
                error_message="Interrupted by server restart.",
                completed_at=datetime.now(UTC),
            )
        )
        # A restart is not the user's fault: return the credit each run spent.
        for session_id in interrupted_ids:
            await refund_credit(db, reference=session_id)
        await db.commit()
        # ``execute`` is annotated as returning Result, which has no rowcount; an
        # UPDATE always yields a CursorResult at runtime.
        interrupted = cast(CursorResult[Any], result).rowcount or 0
        if interrupted:
            logger.warning(
                f"Reconciled {interrupted} session(s) left running by a previous process."
            )
        return interrupted

    @staticmethod
    async def get_session_stats(session_id: str, db: AsyncSession) -> dict[str, Any]:
        source_repo = SourceRepository(db)
        claim_repo = ClaimRepository(db)

        sources = await source_repo.get_by_session(session_id)
        claims = await claim_repo.get_by_session(session_id)

        return {
            "total_sources": len(sources),
            "total_claims": len(claims),
        }
