"""Build the public session payload for a research session.

The response shape is the same for every caller that starts a research, so the
mapping lives here instead of being copied into each route.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.research import ResearchSessionResponse
from app.database.models import ResearchSession
from app.services.depth_config import get_depth_profile
from app.services.session_manager import SessionManager


async def build_session_response(
    session: ResearchSession, db: AsyncSession
) -> ResearchSessionResponse:
    """The public payload for one session, with its counts and limits."""
    stats = await SessionManager.get_session_stats(session.id, db)
    profile = get_depth_profile(session.depth)
    return ResearchSessionResponse(
        id=session.id,
        question=session.question,
        depth=session.depth,
        domain=session.domain,
        geographic_scope=session.geographic_scope,
        time_range=session.time_range,
        max_research_time_minutes=session.max_research_time_minutes,
        min_sources_required=session.min_sources_required,
        output_format=session.output_format,
        status=session.status,
        current_iteration=session.current_iteration,
        max_iterations=profile.max_iterations,
        started_at=session.started_at,
        completed_at=session.completed_at,
        estimated_time_seconds=profile.estimated_seconds,
        error_message=session.error_message,
        total_sources=stats["total_sources"],
        total_claims=stats["total_claims"],
        created_at=session.created_at,
        updated_at=session.updated_at,
    )
