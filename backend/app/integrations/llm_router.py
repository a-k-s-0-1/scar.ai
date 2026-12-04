"""Hybrid Multi-Provider Model Router.

Routes tasks across Tier 1 (Groq fast model), Tier 2 (Gemini Flash) and Tier 3 (Groq
120B) with automatic fallback.

The *order* of the attempts is decided by the adaptive policy in
``app.services.model_router``: task default, escalation for demanding prompts,
cheapest-first conservation under budget pressure, and health-based skipping. This
module owns what the policy deliberately does not: the providers, the cooldowns, the
retries, the per-session budgets and the telemetry that says where a call actually ran.
"""

import asyncio
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from app.api.errors import (
    ExternalAPIError,
    RateLimitExceededError,
    SessionBudgetExceededError,
)
from app.config import get_settings
from app.integrations.gemini_client import GeminiClient
from app.integrations.groq_client import GroqClient
from app.services.model_router import (
    RoutingContext,
    RoutingPlan,
    Tier,
    cooldown_seconds,
    plan_route,
    with_degraded,
)
from app.utils.logger import logger

settings = get_settings()

# Base delay for exponential backoff between retries of a rate-limited call.
RETRY_BASE_DELAY_SECONDS = 2.0

# The tier that produced no text is a failure, not an answer; this is the name the
# logs and telemetry use when every attempt came back empty.
EMPTY_ROUTE = "none"


class TaskType(StrEnum):
    """Categorization of LLM tasks for cost and complexity routing."""

    CLASSIFY = "classify"  # Query routing, action classification, heuristics
    EXTRACT = "extract"  # Structured claim and entity extraction
    SUMMARIZE = "summarize"  # Evidence and source summarization
    CONTRADICTION = "contradiction"  # Contradiction and gap detection
    REASON = "reason"  # Self-correction and decision evaluation
    REPORT = "report"  # Final executive summary and report compilation


@dataclass
class SessionUsage:
    """Model calls, context characters and routing outcomes for one session."""

    calls: int = 0
    context_chars: int = 0
    # "extract:bulk" -> count, so a session can say where its calls actually ran.
    routing: dict[str, int] = field(default_factory=dict)
    # Tiers attempted before the one that answered, summed across calls.
    fallbacks: int = 0
    last_plan: str = ""


@dataclass
class _SessionState:
    """Per-session concurrency slot plus its budget counters."""

    gate: asyncio.Semaphore
    usage: SessionUsage = field(default_factory=SessionUsage)
    # None means "use the global setting"; a depth profile may raise it.
    max_calls: int | None = None
    max_context_chars: int | None = None


@dataclass(frozen=True)
class _CallContext:
    """The routing knowledge attached to the call currently in flight."""

    routing: RoutingContext
    session_id: str | None


# A ContextVar rather than an instance attribute: concurrent sessions share one
# router, and one session's budget pressure must never leak into another's call.
_ROUTING: ContextVar[_CallContext | None] = ContextVar("llm_routing", default=None)


class LLMRouter:
    """Intelligent router dispatching prompts to the optimal free-tier LLM provider."""

    def __init__(self) -> None:
        self.gemini = GeminiClient()
        self.groq = GroqClient()
        # Free-tier providers rate limit per key, so concurrent sessions must not
        # stampede them; every call passes through this shared gate.
        self._gate = asyncio.Semaphore(settings.LLM_MAX_CONCURRENT_CALLS)
        self._retry_attempts = settings.LLM_RETRY_ATTEMPTS
        self._retry_base_delay = RETRY_BASE_DELAY_SECONDS
        # Per-session budgets on top of the shared gate: a single runaway loop
        # cannot drain the provider quota other sessions are waiting on.
        self._sessions: dict[str, _SessionState] = {}
        # Provider health: tier -> monotonic time until which it is skipped, plus
        # how many times in a row it has failed (which sets the cooldown length).
        self._health: dict[Tier, float] = {}
        self._failures: dict[Tier, int] = {}

    def _session_state(self, session_id: str) -> _SessionState:
        state = self._sessions.get(session_id)
        if state is None:
            state = _SessionState(
                gate=asyncio.Semaphore(settings.LLM_MAX_CONCURRENT_CALLS_PER_SESSION)
            )
            self._sessions[session_id] = state
        return state

    @staticmethod
    def _call_budget(state: _SessionState | None) -> int:
        """The session's call ceiling, falling back to the global setting."""
        if state is not None and state.max_calls is not None:
            return state.max_calls
        return settings.LLM_MAX_CALLS_PER_SESSION

    @staticmethod
    def _context_budget(state: _SessionState | None) -> int:
        """The session's context-character ceiling, falling back to the setting."""
        if state is not None and state.max_context_chars is not None:
            return state.max_context_chars
        return settings.LLM_CONTEXT_CHAR_BUDGET

    def configure_session(
        self, session_id: str, *, max_calls: int, max_context_chars: int
    ) -> None:
        """Set a session's budgets from its depth profile before the first call.

        A deep run needs more calls and context than a shallow one, and the
        router is shared by every session, so the ceiling lives on the session's
        own state rather than in a global setting.
        """
        state = self._session_state(session_id)
        state.max_calls = max_calls
        state.max_context_chars = max_context_chars

    def _reserve(
        self, session_id: str, prompt: str, system_instruction: str | None
    ) -> _SessionState:
        """Refuse a call that would exceed the session's call or context budget."""
        state = self._session_state(session_id)
        max_calls = self._call_budget(state)
        if state.usage.calls >= max_calls:
            raise SessionBudgetExceededError(
                session_id,
                "call",
                max_calls,
                state.usage.calls,
            )

        requested = len(prompt) + len(system_instruction or "")
        max_context_chars = self._context_budget(state)
        if state.usage.context_chars + requested > max_context_chars:
            raise SessionBudgetExceededError(
                session_id,
                "context",
                max_context_chars,
                state.usage.context_chars,
            )
        return state

    def _routing_context(
        self,
        task: TaskType,
        prompt: str,
        system_instruction: str | None,
        state: _SessionState | None,
    ) -> RoutingContext:
        """Snapshot what the policy may know about this call, before it is spent."""
        calls = state.usage.calls if state is not None else 0
        context_chars = state.usage.context_chars if state is not None else 0
        return RoutingContext(
            task=task.value,
            prompt_chars=len(prompt) + len(system_instruction or ""),
            call_fraction=calls / max(1, self._call_budget(state)),
            context_fraction=context_chars
            / max(1, self._context_budget(state)),
            fast_enabled=settings.LLM_FAST_TIER_ENABLED,
            degraded=self._degraded_tiers(),
            budget_pressure=settings.LLM_BUDGET_PRESSURE_THRESHOLD,
            complexity_chars=settings.LLM_COMPLEXITY_CHAR_HINT,
        )

    def _degraded_tiers(self) -> tuple[str, ...]:
        """Tiers currently inside their cooldown window."""
        now = time.monotonic()
        return tuple(
            tier.value for tier, until in self._health.items() if until > now
        )

    def _mark_failure(self, tier: Tier) -> None:
        consecutive = self._failures.get(tier, 0) + 1
        self._failures[tier] = consecutive
        self._health[tier] = time.monotonic() + cooldown_seconds(
            base=settings.LLM_PROVIDER_COOLDOWN_SECONDS,
            consecutive_failures=consecutive,
            cap=settings.LLM_PROVIDER_COOLDOWN_MAX_SECONDS,
        )

    def _mark_success(self, tier: Tier) -> None:
        self._health.pop(tier, None)
        self._failures.pop(tier, None)

    def _current_plan(self, task: TaskType) -> RoutingPlan:
        """Plan for the call in flight, with the freshly observed provider health."""
        call = _ROUTING.get()
        context = (
            call.routing if call is not None else RoutingContext(task=task.value)
        )
        return plan_route(with_degraded(context, self._degraded_tiers()))

    def _record_route(
        self, plan: RoutingPlan, task: TaskType, chosen: Tier | None, fallbacks: int
    ) -> None:
        """Write one routing outcome into the owning session's telemetry."""
        call = _ROUTING.get()
        if call is None or call.session_id is None:
            return
        state = self._sessions.get(call.session_id)
        if state is None:
            return
        key = f"{task.value}:{chosen.value if chosen is not None else EMPTY_ROUTE}"
        usage = state.usage
        usage.routing[key] = usage.routing.get(key, 0) + 1
        usage.fallbacks += max(0, fallbacks)
        usage.last_plan = plan.describe()

    def usage(self, session_id: str) -> dict[str, Any]:
        """Return a session's spend against its budget (for telemetry and logs)."""
        state = self._sessions.get(session_id)
        usage = state.usage if state is not None else SessionUsage()
        return {
            "calls": usage.calls,
            "context_chars": usage.context_chars,
            "max_calls": self._call_budget(state),
            "max_context_chars": self._context_budget(state),
            "routing": dict(usage.routing),
            "fallbacks": usage.fallbacks,
            "last_plan": usage.last_plan,
        }

    def release_session(self, session_id: str) -> None:
        """Forget a finished session's budget so the registry does not grow forever."""
        self._sessions.pop(session_id, None)

    def reset(self) -> None:
        """Drop every session budget and cooldown (tests, config changes)."""
        self._sessions.clear()
        self._health.clear()
        self._failures.clear()

    async def generate(
        self,
        task: TaskType,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        session_id: str | None = None,
    ) -> str:
        """Serialize provider access, then retry rate-limited tasks with backoff.

        With a ``session_id`` the call additionally passes that session's own gate
        and budget, so an over-budget session fails fast with a clear error instead
        of queueing behind every other session.
        """
        if session_id is None:
            token = _ROUTING.set(
                _CallContext(
                    routing=self._routing_context(
                        task, prompt, system_instruction, None
                    ),
                    session_id=None,
                )
            )
            try:
                async with self._gate:
                    return await self._generate_with_retry(
                        task, prompt, system_instruction, temperature
                    )
            finally:
                _ROUTING.reset(token)

        state = self._session_state(session_id)
        async with state.gate:
            # Budget checks stay inside the session gate so concurrent tasks of one
            # session cannot both pass the last available slot.
            self._reserve(session_id, prompt, system_instruction)
            token = _ROUTING.set(
                _CallContext(
                    routing=self._routing_context(
                        task, prompt, system_instruction, state
                    ),
                    session_id=session_id,
                )
            )
            try:
                async with self._gate:
                    result = await self._generate_with_retry(
                        task, prompt, system_instruction, temperature
                    )
            finally:
                _ROUTING.reset(token)
            state.usage.calls += 1
            state.usage.context_chars += (
                len(prompt) + len(system_instruction or "") + len(result)
            )
            return result

    async def _generate_with_retry(
        self,
        task: TaskType,
        prompt: str,
        system_instruction: str | None,
        temperature: float,
    ) -> str:
        """Retry only on provider rate limits; other failures surface immediately.

        Every tier already falls back to the next provider internally, so a rate
        limit reaching this point means all tiers were throttled: back off and try
        the cascade again rather than failing the whole research iteration.
        """
        last_error: RateLimitExceededError | None = None
        for attempt in range(1, self._retry_attempts + 1):
            try:
                return await self._dispatch(
                    task, prompt, system_instruction, temperature
                )
            except RateLimitExceededError as e:
                last_error = e
                if attempt >= self._retry_attempts:
                    break
                delay = self._retry_base_delay * (2 ** (attempt - 1))
                logger.warning(
                    f"Providers rate limited on '{task.value}' "
                    f"(attempt {attempt}/{self._retry_attempts}); retrying in {delay:.0f}s. {e.message}"
                )
                await asyncio.sleep(delay)

        assert last_error is not None
        raise last_error

    async def _dispatch(
        self,
        task: TaskType,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> str:
        """Walk the planned ladder until a tier answers with text.

        An empty completion counts as a failure. A reasoning model that spends its
        whole budget thinking returns exactly that, and treating it as an answer is
        how an iteration ends up with zero claims and no error to show for it.
        """
        plan = self._current_plan(task)
        last_error: Exception | None = None
        attempts = 0

        for tier in plan.ladder:
            attempts += 1
            try:
                text = await self._call_tier(
                    tier, task, prompt, system_instruction, temperature
                )
            except RateLimitExceededError:
                # The backoff layer above owns throttling, and must see this error;
                # the cooldown keeps the next attempt off the throttled provider.
                self._mark_failure(tier)
                self._record_route(plan, task, None, attempts - 1)
                raise
            except Exception as exc:  # noqa: BLE001 — one provider down is not the run
                self._mark_failure(tier)
                last_error = exc
                logger.warning(
                    f"Tier {tier.value} failed on '{task.value}': {exc}. "
                    f"Trying the next tier."
                )
                continue

            if text and text.strip():
                self._mark_success(tier)
                self._record_route(plan, task, tier, attempts - 1)
                logger.info(
                    f"Routing '{task.value}' to tier {tier.value} "
                    f"after {attempts - 1} fallback(s) [{plan.describe()}]"
                )
                return text

            logger.warning(
                f"Tier {tier.value} returned an empty response for '{task.value}'; "
                f"trying the next tier."
            )

        self._record_route(plan, task, None, attempts)
        if last_error is not None:
            raise last_error
        return ""

    async def _call_tier(
        self,
        tier: Tier,
        task: TaskType,
        prompt: str,
        system_instruction: str | None,
        temperature: float,
    ) -> str:
        """Call one tier. Providers are unaware of the ladder; this is the seam."""
        if tier is Tier.FAST:
            return await self._call_tier_1(prompt, system_instruction, temperature)

        if tier is Tier.BULK:
            return await self._call_tier_2(prompt, system_instruction, temperature)

        if not settings.GROQ_API_KEY:
            # Documented substitute for the deep tier when Groq is unconfigured.
            return await self._call_tier_2(prompt, system_instruction, temperature)
        return await self._call_tier_3(prompt, system_instruction, temperature)

    async def _call_tier_1(
        self, prompt: str, system_instruction: str | None, temperature: float
    ) -> str:
        """Call the small Groq model; its own rate limits, separate from the deep model."""
        if not settings.GROQ_API_KEY:
            raise ExternalAPIError(
                "Groq", "GROQ_API_KEY is not configured; the fast tier is unavailable."
            )
        logger.info(f"Calling fast tier (Groq, {settings.GROQ_FAST_MODEL})")
        return await self.groq.generate(
            prompt,
            model=settings.GROQ_FAST_MODEL,
            temperature=temperature,
            system_prompt=system_instruction,
        )

    async def _call_tier_2(
        self, prompt: str, system_instruction: str | None, temperature: float
    ) -> str:
        """Call Gemini Flash."""
        if not settings.GEMINI_API_KEY:
            # The ladder decides what happens next; falling back to another tier
            # here would hide the missing configuration from the telemetry.
            raise ExternalAPIError(
                "Gemini",
                "GEMINI_API_KEY is not configured; the bulk tier is unavailable.",
            )
        logger.info(f"Calling bulk tier (Gemini, {settings.GEMINI_MODEL})")
        return await self.gemini.generate(
            prompt,
            model=settings.GEMINI_MODEL,
            temperature=temperature,
            system_instruction=system_instruction,
        )

    async def _call_tier_3(
        self, prompt: str, system_instruction: str | None, temperature: float
    ) -> str:
        """Call Groq 120B / fast inference."""
        logger.info(f"Calling deep tier (Groq, {settings.GROQ_MODEL})")
        return await self.groq.generate(
            prompt,
            model=settings.GROQ_MODEL,
            temperature=temperature,
            system_prompt=system_instruction,
        )


llm_router = LLMRouter()
