"""Final research report API endpoint."""

from typing import Any

from fastapi import APIRouter

from app.api.dependencies import (
    CurrentUser,
    DbSession,
    load_authorized_session,
)
from app.services.report_generator import ReportGenerator

router = APIRouter(prefix="/api/research", tags=["Reports"])


@router.get(
    "/{session_id}/report",
    summary="Get finalized research synthesis report",
)
async def get_report(
    session_id: str,
    db: DbSession,
    auth: CurrentUser,
) -> dict[str, Any]:
    """Retrieve or generate the final executive summary and compiled report."""
    session = await load_authorized_session(db, session_id, auth)

    # If already compiled and stored in report_data, return it directly
    if session.report_data:
        return session.report_data

    # If session is completed or stopped but report_data not yet generated, compile it now
    generator = ReportGenerator(session_id)
    report = await generator.generate_report(db=db)
    await db.commit()
    return report
