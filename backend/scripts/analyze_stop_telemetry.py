"""Print the recorded gain/coverage curves and stop reasons per session.

This is the calibration harness behind ``depth_config``'s ``StopPolicy`` and run
budgets. It reads ``research_agent.db`` read-only and never writes: the point is
to check two failure modes against real runs — stopping while coverage is still
climbing, and burning the iteration cap with near-zero gain.

Usage: ``cd backend && ../.venv/Scripts/python.exe scripts/analyze_stop_telemetry.py``
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "research_agent.db"

ITERATION_CAPS = {"shallow": 3, "standard": 5, "deep": 8}


def main() -> None:
    connection = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row

    sessions = connection.execute(
        "select id, depth, status, current_iteration, max_research_time_minutes "
        "from research_sessions order by created_at"
    ).fetchall()

    for session in sessions:
        session_id = session["id"]
        cap = ITERATION_CAPS.get(session["depth"], 5)
        events = connection.execute(
            "select payload from session_events "
            "where session_id = ? and event_type = 'iteration_complete' "
            "order by seq",
            (session_id,),
        ).fetchall()
        curve = [
            (json.loads(event["payload"]).get("information_gain"),
             json.loads(event["payload"]).get("coverage"))
            for event in events
        ]
        decisions = connection.execute(
            "select iteration_number, selected_action, action_reasoning "
            "from decisions where session_id = ? order by iteration_number",
            (session_id,),
        ).fetchall()
        stop = decisions[-1] if decisions else None

        early = session["status"] == "completed" and session["current_iteration"] < cap
        flag = "EARLY" if early else "     "
        print(
            f"{flag} {session_id[:8]} {session['depth']:<8} "
            f"{session['status']:<9} {session['current_iteration']}/{cap} iters, "
            f"cap {session['max_research_time_minutes']} min"
        )
        print(
            "      gain/coverage: "
            + ", ".join(
                f"{gain:.3f}/{coverage:.3f}"
                for gain, coverage in curve
                if gain is not None and coverage is not None
            )
        )
        if stop is not None:
            print(
                f"      last decision {stop['iteration_number']}: "
                f"{stop['selected_action']} :: {stop['action_reasoning']}"
            )


if __name__ == "__main__":
    main()
