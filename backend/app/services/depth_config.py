"""Single source of truth for per-depth research limits and coverage targets.

Before this module, depth semantics were duplicated across the orchestrator
(max iterations), the metrics layer (claim targets), the API schema (estimated
duration), and the frontend (depth -> iteration map). Any change to one drifted
from the others silently. Every consumer now reads one profile.

Since 2026-12-02 the profile also carries the recorded-telemetry calibration:
``stop_policy`` (the JEV thresholds that depth applies) and the run budgets
(wall clock, LLM calls, context characters, search queries). Recorded deep runs
spent roughly two minutes per iteration and died at 6, 4 or 2 of 8 iterations on
a 10-minute cap, so the budgets now scale with the work the cap implies.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class StopPolicy:
    """Thresholds the JEV decision rules apply at one depth.

    The defaults mirror the V1 constants exactly, which is what the shallow
    profile keeps: calibration must not silently change how a quick run behaves.
    """

    novelty_plateau_gain: float
    diminishing_gain: float
    coverage_floor: float
    convergence_coverage: float
    weak_plateau_coverage: float
    marginal_coverage_delta: float
    plateau_patience: int
    #: Earliest iteration a soft stop (convergence, diminishing returns or
    #: stagnation) may fire at. Standard and deep set this to their cap, so the
    #: only way those runs end before the iteration limit is time or budget.
    #: Measured deep run b96a6807 hit 0 gain for four iterations but was still
    #: adding coverage (0.758 -> 0.787) when diminishing returns stopped it at
    #: 7 of 8; the depth's freed budget is what the extra iteration is for.
    min_iterations: int


SHALLOW_POLICY = StopPolicy(
    novelty_plateau_gain=0.15,
    diminishing_gain=0.10,
    coverage_floor=0.65,
    convergence_coverage=0.75,
    weak_plateau_coverage=0.55,
    marginal_coverage_delta=0.03,
    plateau_patience=3,
    min_iterations=1,
)

# Standard curve 82b70208: gains 1.0, 0.391, 0.247, 0.317 with coverage
# 0.611 -> 0.949 at iteration 4, so a 0.75 convergence target never described
# a finished standard question. A standard run spends all five iterations; the
# only early ends are the time and budget guardrails.
STANDARD_POLICY = StopPolicy(
    novelty_plateau_gain=0.15,
    diminishing_gain=0.10,
    coverage_floor=0.65,
    convergence_coverage=0.85,
    weak_plateau_coverage=0.55,
    marginal_coverage_delta=0.03,
    plateau_patience=3,
    min_iterations=5,
)

# Deep curve 8821e23b reached only 0.819 coverage after six iterations. Measured
# run b96a6807 then showed a deep run can still be adding coverage when yields
# flatten, so a deep run spends all eight and lets time/budget be the guardrail.
DEEP_POLICY = StopPolicy(
    novelty_plateau_gain=0.15,
    diminishing_gain=0.10,
    coverage_floor=0.65,
    convergence_coverage=0.90,
    weak_plateau_coverage=0.55,
    marginal_coverage_delta=0.03,
    plateau_patience=4,
    min_iterations=8,
)


@dataclass(frozen=True)
class DepthProfile:
    """Limits and coverage targets for one research depth."""

    name: str
    max_iterations: int
    target_claims: int
    target_sources: int
    target_entities: int
    estimated_seconds: int
    #: Wall-clock budget. Measured deep run b96a6807 took 20.5 min for seven
    #: iterations (~2.9 min each), so eight need about 24 plus report time; 30
    #: leaves headroom. Standard spends ~1.5 min per iteration.
    max_research_time_minutes: int
    #: Per-session LLM call ceiling. Recorded standard run used 89 calls in four
    #: iterations; deeper runs extract more per iteration.
    llm_call_budget: int
    #: Per-session prompt+completion character ceiling.
    llm_context_char_budget: int
    #: Thresholds the JEV rules apply at this depth.
    stop_policy: StopPolicy


PROFILES: dict[str, DepthProfile] = {
    "shallow": DepthProfile(
        name="shallow",
        max_iterations=3,
        target_claims=30,
        target_sources=10,
        target_entities=40,
        estimated_seconds=360,
        max_research_time_minutes=6,
        llm_call_budget=150,
        llm_context_char_budget=600_000,
        stop_policy=SHALLOW_POLICY,
    ),
    "standard": DepthProfile(
        name="standard",
        max_iterations=5,
        target_claims=60,
        target_sources=15,
        target_entities=80,
        estimated_seconds=840,
        max_research_time_minutes=14,
        llm_call_budget=300,
        llm_context_char_budget=900_000,
        stop_policy=STANDARD_POLICY,
    ),
    "deep": DepthProfile(
        name="deep",
        max_iterations=8,
        target_claims=120,
        target_sources=25,
        target_entities=160,
        estimated_seconds=1800,
        max_research_time_minutes=30,
        llm_call_budget=500,
        llm_context_char_budget=1_500_000,
        stop_policy=DEEP_POLICY,
    ),
}

DEFAULT_DEPTH = "standard"


def get_depth_profile(depth: str) -> DepthProfile:
    """Return the profile for a depth, falling back to the standard profile."""
    return PROFILES.get(depth, PROFILES[DEFAULT_DEPTH])


def resolve_time_budget_minutes(depth: str, requested: int) -> int:
    """Lift a requested time budget to the depth floor, never lower it.

    A client that still sends the old 10-minute deep cap cannot complete eight
    recorded iterations, so the profile's budget wins. A larger explicit request
    is honoured: asking for more time is never the failure this guards against.
    """
    return max(requested, get_depth_profile(depth).max_research_time_minutes)
