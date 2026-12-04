"""Adaptive model routing: which tier to attempt, in what order, and why.

Routing by task label alone is a good default and a poor policy. It cannot tell "this
session has spent 82 % of its call budget" from "nothing has been spent yet", and when
a provider goes down every call quietly moves to the most expensive tier with no trace
of the move — which is exactly what happened on 2026-12-02, when all eight extraction
calls fell through to Groq because the bulk tier was returning 503.

This module is the policy half: pure, clock-free and provider-free, so the rules are
testable as a table. The caller owns the providers and the fallbacks; here we only
decide the order of attempts and record why.

Rules, in the order they apply:

1. **Task default.** Classification starts on the fast tier, extraction and summarisation start
   bulk, everything else starts deep. This is the V1 cascade, expressed as a ladder.
2. **Escalation on demand.** A demanding extraction (prompt at or above the complexity
   hint) starts deep, because the bulk model is where long structured extraction
   usually degrades.
3. **Conservation under budget pressure.** Once either the call or the context budget
   is at the threshold, the ladder is re-sorted cheapest-first instead of refusing the
   call: an extra cheap call is better than a failed iteration, and an expensive one
   is no longer affordable.
4. **Provider health.** A tier in its cooldown is skipped. If every tier is cooling
   down, the full default ladder is used anyway — a degraded provider is a bad bet,
   but an empty ladder is a certain failure. That case is flagged, never silent.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum

DEFAULT_BUDGET_PRESSURE = 0.8
DEFAULT_COMPLEXITY_CHARS = 4000
DEFAULT_COOLDOWN_CAP_SECONDS = 600.0


class Tier(StrEnum):
    """Inference tiers, ordered cheapest first."""

    FAST = "fast"
    BULK = "bulk"
    DEEP = "deep"


_TIER_ORDER = {Tier.FAST: 0, Tier.BULK: 1, Tier.DEEP: 2}

# Task labels that should try the fast, cheapest tier first.
FAST_FIRST_TASKS = frozenset({"classify"})
# Task labels that sit comfortably on the bulk tier unless the prompt is demanding.
BULK_TASKS = frozenset({"extract", "summarize"})

FAST_LADDER = (Tier.FAST, Tier.BULK, Tier.DEEP)
BULK_LADDER = (Tier.BULK, Tier.DEEP)
DEEP_LADDER = (Tier.DEEP, Tier.BULK)


@dataclass(frozen=True)
class RoutingContext:
    """Everything the policy is allowed to know about one call."""

    task: str
    prompt_chars: int = 0
    call_fraction: float = 0.0
    context_fraction: float = 0.0
    fast_enabled: bool = True
    degraded: tuple[str, ...] = ()
    budget_pressure: float = DEFAULT_BUDGET_PRESSURE
    complexity_chars: int = DEFAULT_COMPLEXITY_CHARS

    @property
    def demanding(self) -> bool:
        """Whether the prompt is large enough to justify the expensive tier."""
        return self.prompt_chars >= self.complexity_chars

    @property
    def under_pressure(self) -> bool:
        """Whether either session budget has reached its conservation threshold."""
        return max(self.call_fraction, self.context_fraction) >= self.budget_pressure


@dataclass(frozen=True)
class RoutingPlan:
    """An ordered ladder of attempts plus the reason it was chosen."""

    ladder: tuple[Tier, ...]
    reason: str
    downgraded: bool = False
    skipped: tuple[Tier, ...] = ()
    degraded: bool = False

    def describe(self) -> str:
        """Compact one-line form for logs and telemetry."""
        return f"{'->'.join(tier.value for tier in self.ladder)} ({self.reason})"


def _base_ladder(task: str, demanding: bool) -> tuple[Tier, ...]:
    """The task's ladder when nothing else is known, i.e. the V1 cascade."""
    name = (task or "").lower()
    if name in FAST_FIRST_TASKS:
        return FAST_LADDER
    if name in BULK_TASKS:
        return DEEP_LADDER if demanding else BULK_LADDER
    return DEEP_LADDER


def _unique(ladder: list[Tier]) -> tuple[Tier, ...]:
    """De-duplicate while keeping order."""
    return tuple(dict.fromkeys(ladder))


def plan_route(context: RoutingContext) -> RoutingPlan:
    """Order the attempts for one call and explain the choice."""
    base = _base_ladder(context.task, context.demanding)
    ladder = list(base)
    reasons: list[str] = []
    downgraded = False

    if not context.fast_enabled:
        ladder = [tier for tier in ladder if tier is not Tier.FAST]
        reasons.append("fast tier disabled")

    if context.under_pressure:
        cheapest_first = sorted(ladder, key=_TIER_ORDER.__getitem__)
        if cheapest_first != ladder:
            downgraded = True
        ladder = cheapest_first
        pressure = max(context.call_fraction, context.context_fraction)
        reasons.append(f"budget pressure {pressure:.0%}")

    skipped = tuple(tier for tier in ladder if tier.value in context.degraded)
    healthy = [tier for tier in ladder if tier.value not in context.degraded]
    degraded = False
    if skipped:
        reasons.append("skipped " + ", ".join(tier.value for tier in skipped))
        if healthy:
            ladder = healthy
        else:
            # Never hand back an empty ladder: an unhealthy provider is still a
            # better bet than no attempt at all, but the caller must be able to
            # see that the plan is degraded.
            degraded = True
            ladder = list(base)
            reasons.append("every tier cooling down; using the default ladder")

    if not reasons:
        reasons.append("task default")

    return RoutingPlan(
        ladder=_unique(ladder),
        reason="; ".join(reasons),
        downgraded=downgraded,
        skipped=skipped,
        degraded=degraded,
    )


def with_degraded(context: RoutingContext, degraded: tuple[str, ...]) -> RoutingContext:
    """Return the context with the current provider health applied."""
    if degraded == context.degraded:
        return context
    return replace(context, degraded=degraded)


def cooldown_seconds(
    base: float,
    consecutive_failures: int,
    cap: float = DEFAULT_COOLDOWN_CAP_SECONDS,
) -> float:
    """How long to skip a tier after this many failures in a row.

    The delay doubles, because a provider that fails twice is usually down for
    minutes rather than seconds: with a flat cooldown every later call pays the same
    probe — on 2026-12-02 that was a 45 s timeout, three times, per extraction.
    A zero base disables skipping entirely.
    """
    if base <= 0:
        return 0.0
    exponent = max(0, consecutive_failures - 1)
    return min(cap, base * 2**exponent)
