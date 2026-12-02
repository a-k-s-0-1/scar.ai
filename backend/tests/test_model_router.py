"""Tests for the adaptive model router (V2 2.5).

The policy is a table: task, budget and provider health in, ladder out. The wiring
tests then hold the router to the behaviour the policy exists for — an empty or failed
tier must never be treated as an answer, and the session telemetry must say where the
call actually ran.
"""

import pytest

from app.integrations import llm_router as router_module
from app.integrations.llm_router import LLMRouter, TaskType, Tier
from app.services.model_router import (
    BULK_LADDER,
    DEEP_LADDER,
    LOCAL_LADDER,
    RoutingContext,
    cooldown_seconds,
    plan_route,
)

# --------------------------------------------------------------------------- policy


@pytest.mark.parametrize(
    ("task", "expected"),
    [
        ("classify", LOCAL_LADDER),
        ("extract", BULK_LADDER),
        ("summarize", BULK_LADDER),
        ("report", DEEP_LADDER),
        ("contradiction", DEEP_LADDER),
        ("reason", DEEP_LADDER),
        # An unknown task keeps V1's cascade rather than inventing a cheap default.
        ("something-new", DEEP_LADDER),
    ],
)
def test_task_default_ladders_match_the_v1_cascade(task: str, expected: tuple) -> None:
    plan = plan_route(RoutingContext(task=task))
    assert plan.ladder == expected
    assert plan.reason == "task default"
    assert plan.downgraded is False


def test_demanding_extraction_escalates_to_the_deep_tier() -> None:
    plan = plan_route(RoutingContext(task="extract", prompt_chars=5000))
    assert plan.ladder == DEEP_LADDER
    assert plan.downgraded is False


def test_budget_pressure_conserves_instead_of_refusing() -> None:
    plan = plan_route(RoutingContext(task="report", call_fraction=0.85))
    assert plan.ladder == BULK_LADDER
    assert plan.downgraded is True
    assert "budget pressure" in plan.reason


def test_context_pressure_alone_also_conserves() -> None:
    plan = plan_route(RoutingContext(task="classify", context_fraction=0.9))
    assert plan.ladder == LOCAL_LADDER  # already cheapest-first
    assert plan.downgraded is False


def test_local_tier_can_be_disabled() -> None:
    plan = plan_route(RoutingContext(task="classify", local_enabled=False))
    assert plan.ladder == (Tier.BULK, Tier.DEEP)
    assert Tier.LOCAL not in plan.ladder


def test_a_cooling_down_tier_is_skipped() -> None:
    plan = plan_route(RoutingContext(task="extract", degraded=("bulk",)))
    assert plan.ladder == (Tier.DEEP,)
    assert plan.skipped == (Tier.BULK,)


def test_every_tier_cooling_down_still_yields_a_ladder() -> None:
    plan = plan_route(
        RoutingContext(task="extract", degraded=("bulk", "deep"))
    )
    assert plan.ladder == BULK_LADDER
    assert plan.degraded is True
    assert "cooling down" in plan.reason


def test_a_failing_provider_cools_down_for_longer_each_time() -> None:
    """A flat cooldown makes every later call pay the same probe."""
    assert cooldown_seconds(60, 1) == 60
    assert cooldown_seconds(60, 2) == 120
    assert cooldown_seconds(60, 3) == 240
    assert cooldown_seconds(60, 10, cap=600) == 600
    assert cooldown_seconds(0, 5) == 0.0


def test_plan_never_returns_an_empty_ladder() -> None:
    for task in ("classify", "extract", "report", "unknown"):
        for fraction in (0.0, 0.5, 0.99):
            plan = plan_route(
                RoutingContext(
                    task=task,
                    call_fraction=fraction,
                    context_fraction=fraction,
                    degraded=("local", "bulk", "deep"),
                )
            )
            assert plan.ladder, f"{task} at {fraction} produced no attempt"


# ---------------------------------------------------------------------------- wiring


def _router(monkeypatch: pytest.MonkeyPatch) -> LLMRouter:
    router = LLMRouter()
    router.reset()
    router._retry_base_delay = 0.0
    monkeypatch.setattr(router_module.settings, "LLM_PROVIDER_COOLDOWN_SECONDS", 60)
    return router


@pytest.mark.asyncio
async def test_an_empty_tier_response_escalates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reasoning model that returns no text must not be treated as success."""
    router = _router(monkeypatch)
    attempted: list[str] = []

    async def fake_tier(tier, task, prompt, system, temp) -> str:
        attempted.append(tier.value)
        return "" if tier is Tier.BULK else "extracted claims"

    monkeypatch.setattr(router, "_call_tier", fake_tier)

    result = await router.generate(TaskType.EXTRACT, "prompt", session_id="s-empty")

    assert result == "extracted claims"
    assert attempted == ["bulk", "deep"]
    assert router.usage("s-empty")["routing"] == {"extract:deep": 1}
    assert router.usage("s-empty")["fallbacks"] == 1


@pytest.mark.asyncio
async def test_a_failed_provider_is_skipped_on_the_next_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """One 503 puts the tier in cooldown instead of being retried by every call."""
    router = _router(monkeypatch)
    attempted: list[str] = []
    fail_bulk = {"on": True}

    async def fake_tier(tier, task, prompt, system, temp) -> str:
        attempted.append(tier.value)
        if tier is Tier.BULK and fail_bulk["on"]:
            raise router_module.ExternalAPIError("Gemini", "503 high demand")
        return "ok"

    monkeypatch.setattr(router, "_call_tier", fake_tier)

    assert await router.generate(TaskType.EXTRACT, "p", session_id="s-1") == "ok"
    fail_bulk["on"] = False
    attempted.clear()

    assert await router.generate(TaskType.EXTRACT, "p", session_id="s-1") == "ok"
    assert attempted == ["deep"], "the cooling-down bulk tier must not be attempted"
    assert router._failures[Tier.BULK] == 1


@pytest.mark.asyncio
async def test_all_tiers_empty_returns_empty_rather_than_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A run continues with no claims instead of dying on an unhelpful exception."""
    router = _router(monkeypatch)

    async def fake_tier(tier, task, prompt, system, temp) -> str:
        return "   "

    monkeypatch.setattr(router, "_call_tier", fake_tier)

    assert await router.generate(TaskType.EXTRACT, "p", session_id="s-2") == ""
    assert router.usage("s-2")["routing"] == {"extract:none": 1}


@pytest.mark.asyncio
async def test_the_last_provider_error_still_surfaces(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """V1 surfaced provider failures; routing must not swallow them."""
    router = _router(monkeypatch)

    async def fake_tier(tier, task, prompt, system, temp) -> str:
        raise router_module.ExternalAPIError("Groq", "connection reset")

    monkeypatch.setattr(router, "_call_tier", fake_tier)

    with pytest.raises(router_module.ExternalAPIError):
        await router.generate(TaskType.REPORT, "p", session_id="s-3")


@pytest.mark.asyncio
async def test_telemetry_stays_with_its_own_session(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two concurrent sessions must not pool their routing counters."""
    router = _router(monkeypatch)

    async def fake_tier(tier, task, prompt, system, temp) -> str:
        return "ok"

    monkeypatch.setattr(router, "_call_tier", fake_tier)

    await router.generate(TaskType.EXTRACT, "p", session_id="a")
    await router.generate(TaskType.REPORT, "p", session_id="b")

    assert router.usage("a")["routing"] == {"extract:bulk": 1}
    assert router.usage("b")["routing"] == {"report:deep": 1}
    assert router.usage("a")["last_plan"]


@pytest.mark.asyncio
async def test_budget_pressure_is_visible_in_the_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Once the session is nearly out of calls, the plan says it conserved."""
    router = _router(monkeypatch)
    monkeypatch.setattr(router_module.settings, "LLM_MAX_CALLS_PER_SESSION", 10)

    async def fake_tier(tier, task, prompt, system, temp) -> str:
        return "ok"

    monkeypatch.setattr(router, "_call_tier", fake_tier)

    state = router._session_state("s-4")
    state.usage.calls = 9

    await router.generate(TaskType.REPORT, "p", session_id="s-4")

    assert router.usage("s-4")["routing"] == {"report:bulk": 1}
    assert "budget pressure" in str(router.usage("s-4")["last_plan"])
