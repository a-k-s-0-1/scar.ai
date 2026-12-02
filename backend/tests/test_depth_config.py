"""Tests for the shared per-depth configuration profiles."""

import pytest

from app.services.depth_config import (
    DEFAULT_DEPTH,
    PROFILES,
    get_depth_profile,
    resolve_time_budget_minutes,
)

DOCUMENTED_MAX_ITERATIONS = {"shallow": 3, "standard": 5, "deep": 8}
SCALING_FIELDS = (
    "max_iterations",
    "target_claims",
    "target_sources",
    "target_entities",
    "estimated_seconds",
    "max_research_time_minutes",
    "llm_call_budget",
    "llm_context_char_budget",
)


def test_all_depths_have_profiles() -> None:
    """Every depth the API accepts resolves to a profile."""
    assert set(PROFILES) == {"shallow", "standard", "deep"}


@pytest.mark.parametrize(("depth", "max_iterations"), DOCUMENTED_MAX_ITERATIONS.items())
def test_iteration_caps_match_documented_semantics(depth: str, max_iterations: int) -> None:
    """The PRD/memory-doc caps (3/5/8) are the single source of truth."""
    assert get_depth_profile(depth).max_iterations == max_iterations


def test_profiles_scale_monotonically() -> None:
    """Deeper research never has weaker limits or smaller targets."""
    profiles = [get_depth_profile(d) for d in ("shallow", "standard", "deep")]
    for field in SCALING_FIELDS:
        values = [getattr(profile, field) for profile in profiles]
        assert values == sorted(values), f"{field} does not scale with depth"
        assert len(set(values)) == 3, f"{field} is identical across depths"


def test_unknown_depth_falls_back_to_standard() -> None:
    """An unrecognized depth is treated as standard instead of crashing a session."""
    assert get_depth_profile("unlimited").name == DEFAULT_DEPTH


def test_deep_time_budget_covers_eight_recorded_iterations() -> None:
    """Recorded deep runs spend about two minutes per iteration (8821e23b, 6473d841)."""
    assert get_depth_profile("deep").max_research_time_minutes >= 8 * 2


def test_resolve_time_budget_never_drops_below_the_depth_floor() -> None:
    """A stale 10-minute deep request gets the deep budget; a larger ask is kept."""
    assert (
        resolve_time_budget_minutes("deep", 10)
        == get_depth_profile("deep").max_research_time_minutes
    )
    assert resolve_time_budget_minutes("deep", 30) == 30
    assert resolve_time_budget_minutes("shallow", 10) == 10


def test_standard_and_deep_only_stop_at_their_iteration_cap() -> None:
    """Measured deep run b96a6807 stopped at 7/8 on diminishing returns; that is
    now impossible, so the cap (or a time/budget guardrail) is the only end."""
    for depth in ("standard", "deep"):
        profile = get_depth_profile(depth)
        assert profile.stop_policy.min_iterations == profile.max_iterations
    # Shallow keeps the V1 policy exactly: calibration must not change quick runs.
    shallow = get_depth_profile("shallow").stop_policy
    assert shallow.min_iterations == 1
    assert shallow.convergence_coverage == 0.75
    assert shallow.plateau_patience == 3
