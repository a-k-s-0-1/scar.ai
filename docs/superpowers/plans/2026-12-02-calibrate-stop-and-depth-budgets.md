# Calibrated Stop Policy and Per-Depth Run Budgets Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop deep and standard runs being cut short before their iteration cap by calibrating the JEV thresholds to recorded telemetry and scaling each depth's time, search and LLM budgets, then remove every em and en dash from the frontend.

**Architecture:** `depth_config.py` owns one `DepthProfile` per depth and gains a frozen `StopPolicy` per profile, so the decision engine consumes a policy instead of module constants. The API floors `max_research_time_minutes` to the depth profile, the orchestrator sets the session's LLM budget from the profile, and `llm_router` accepts a per-session override.

**Tech Stack:** FastAPI, SQLAlchemy async core, pydantic v2, Next 16 / React 19, pytest, ruff, mypy, node --test.

**Spec:** `.planning/todos/2026-09-27-calibrate-stop-heuristics.md`

## Global Constraints

- Fix causes, not symptoms; no new dependencies; V1 behaviour and V1 tests stay green.
- No template, no style refactor, no unrequested features.
- Recorded sessions are the calibration source (see `backend/scripts/analyze_stop_telemetry.py`).
- Frontend source must contain zero U+2014 and zero U+2013 characters (next-dev generated `AGENTS.md` excluded).

## Calibration Evidence

| Depth | Session | Iterations reached / cap | Stop | Gain curve | Coverage curve |
|-------|---------|--------------------------|------|------------|----------------|
| shallow | `74611b9f` | 2 / 3 | time 5 min | 1.0, 0.553 | 0.75, 0.952 |
| shallow | `d5925c0f` | 1 / 3 | time 5 min | 1.0 | 0.815 |
| standard | `82b70208` | 5 / 5 | time 8 min | 1.0, 0.391, 0.247, 0.317 | 0.611, 0.787, 0.871, 0.949 |
| deep | `8821e23b` | 6 / 8 | time 10 min | 1.0, 0.364, 0.198, 0.227, 0.024, 0.22 | 0.393, 0.548, 0.632, 0.726, 0.737, 0.819 |
| deep | `6473d841` | 4 / 8 | time 10 min | 1.0, 0.45, 0.329, 0.163 | 0.417, 0.627, 0.773, 0.828 |
| deep | `bc36ea74` | 2 / 8 | time 10 min | 1.0, 0.449 | 0.441, 0.66 |
| deep | `47a133ca` | 8 / 8 | iteration cap | 1.0, 0.5, ... | 0.37 ... 0.95 |

Deep runs spend roughly 1.5 to 2 minutes per iteration, so 8 iterations need 12 to 16 minutes plus provider backoff. Every recorded error is a Tavily 401 or a server restart, never a budget stop.

| Depth | Time budget | LLM calls | Context chars | Estimated seconds | Convergence coverage | Min iteration | Patience |
|-------|-------------|-----------|---------------|-------------------|----------------------|---------------|----------|
| shallow | 6 min | 150 | 600 000 | 360 | 0.75 | 1 | 3 |
| standard | 14 min | 300 | 900 000 | 840 | 0.85 | 5 (the cap) | 3 |
| deep | 30 min | 500 | 1 500 000 | 1800 | 0.90 | 8 (the cap) | 4 |

After the first live restart, measured run `b96a6807` stopped at 7 of 8 on
diminishing returns (coverage 0.758 to 0.787), so the soft stop rules are
disabled for standard and deep: those runs end at the iteration cap unless the
wall clock or the budget runs out. Measured run `c761312b` then reached 8 of 8
in 21.7 minutes under a Gemini 503 / Groq 429 window, and the report was still
generated.

## Review Focus

- A deep run that converges on thin coverage, the failure the floor and the 0.90 target prevent.
- A shallow run whose behaviour changed, which would break V1 semantics.
- A standard run that still stops at 4 of 5 because the time floor never reaches the orchestrator.
- A deep session whose LLM budget override leaks into another session, since the router is shared.
- A frontend string whose sentence stops making sense after the dash is replaced.

---

### Task 1: Calibration script and frozen per-depth stop policies

**Files:**
- Create: `backend/scripts/analyze_stop_telemetry.py`
- Modify: `backend/app/services/depth_config.py`
- Test: `backend/tests/test_depth_config.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `StopPolicy(novelty_plateau_gain, diminishing_gain, coverage_floor, convergence_coverage, weak_plateau_coverage, marginal_coverage_delta, plateau_patience, min_iterations)`; `DepthProfile.stop_policy`, `.max_research_time_minutes`, `.llm_call_budget`, `.llm_context_char_budget`; `resolve_time_budget_minutes(depth, requested) -> int`.

- [ ] **Step 1: Write the failing test**

In `backend/tests/test_depth_config.py` add:

```python
from app.services.depth_config import (
    DEFAULT_DEPTH,
    PROFILES,
    get_depth_profile,
    resolve_time_budget_minutes,
)

def test_budget_fields_scale_with_depth() -> None:
    """Time, call and context budgets all grow with the research depth."""
    for field in ("max_research_time_minutes", "llm_call_budget", "llm_context_char_budget"):
        values = [getattr(get_depth_profile(d), field) for d in ("shallow", "standard", "deep")]
        assert values == sorted(values) and len(set(values)) == 3

def test_deep_time_budget_completes_eight_iterations() -> None:
    """Recorded deep runs spend ~2 min per iteration; the budget must cover eight."""
    assert get_depth_profile("deep").max_research_time_minutes >= 8 * 2

def test_resolve_time_budget_never_goes_below_the_depth_floor() -> None:
    """A client asking for 10 minutes on a deep run gets the deep budget, not its own."""
    assert resolve_time_budget_minutes("deep", 10) == get_depth_profile("deep").max_research_time_minutes
    assert resolve_time_budget_minutes("deep", 30) == 30
    assert resolve_time_budget_minutes("shallow", 10) == 10

def test_deep_policy_keeps_digging_past_a_plateau() -> None:
    """Six of eight iterations is the earliest a deep run may converge."""
    assert get_depth_profile("deep").stop_policy.min_iterations >= 6
    assert get_depth_profile("standard").stop_policy.min_iterations >= 4
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && ../.venv/Scripts/python.exe -m pytest tests/test_depth_config.py -q`
Expected: FAIL with `ImportError: cannot import name 'resolve_time_budget_minutes'`

- [ ] **Step 3: Implement the policy, budgets and resolver in `depth_config.py`**

Add above `PROFILES`:

```python
@dataclass(frozen=True)
class StopPolicy:
    """Thresholds the JEV rules apply at one depth (calibrated 2026-12-02)."""

    novelty_plateau_gain: float
    diminishing_gain: float
    coverage_floor: float
    convergence_coverage: float
    weak_plateau_coverage: float
    marginal_coverage_delta: float
    plateau_patience: int
    #: Early iteration the soft stop rules may fire at; a deep run may not
    #: converge or stop on diminishing returns before six of its eight.
    min_iterations: int


SHALLOW_POLICY = StopPolicy(0.15, 0.10, 0.65, 0.75, 0.55, 0.03, 3, 1)
STANDARD_POLICY = StopPolicy(0.15, 0.10, 0.65, 0.85, 0.55, 0.03, 3, 4)
DEEP_POLICY = StopPolicy(0.15, 0.10, 0.65, 0.90, 0.55, 0.03, 4, 6)


def resolve_time_budget_minutes(depth: str, requested: int) -> int:
    """Lift a requested time budget to the depth floor, never lower it."""
    return max(requested, get_depth_profile(depth).max_research_time_minutes)
```

Add the fields per profile and set `estimated_seconds` to `minutes * 60`: shallow `max_research_time_minutes=6, llm_call_budget=150, llm_context_char_budget=600_000, stop_policy=SHALLOW_POLICY, estimated_seconds=360`; standard `14, 300, 900_000, STANDARD_POLICY, 840`; deep `30, 500, 1_500_000, DEEP_POLICY, 1800`.

- [ ] **Step 4: Write `backend/scripts/analyze_stop_telemetry.py`** that opens `backend/research_agent.db`, prints per session its depth, status, iteration cap, stop reason from `decisions`, and the `information_gain`/`coverage` curve from `session_events` where `event_type='iteration_complete'`, flagging runs that stopped before their cap.

- [ ] **Step 5: Run the depth tests, then the full suite**

Run: `cd backend && ../.venv/Scripts/python.exe -m pytest tests/test_depth_config.py tests/test_additional_endpoints.py -q`
Expected: depth tests pass; `test_session_response_exposes_depth_profile` FAILS on the old `estimated_time_seconds` until Task 5 updates it (or update it now to 1800, per the calibration table).

- [ ] **Step 6: Commit**

```bash
git add backend/app/services/depth_config.py backend/tests/test_depth_config.py backend/scripts/analyze_stop_telemetry.py
git commit -m "feat: calibrate per-depth stop policies and run budgets from telemetry"
```

---

### Task 2: Decision engine consumes a stop policy

**Files:**
- Modify: `backend/app/services/decision_engine.py`
- Test: `backend/tests/test_decision_engine.py`

**Interfaces:**
- Consumes: `StopPolicy` from Task 1.
- Produces: `DecisionEngine(session_id, policy: StopPolicy | None = None)`; default policy keeps V1 constants.

- [ ] **Step 1: Write the failing test**

```python
from app.services.depth_config import get_depth_profile
from app.services.decision_engine import ActionType, DecisionEngine, KnowledgeState

def _plateaued_state(**overrides: object) -> KnowledgeState:
    base: dict[str, object] = {
        "iteration": 4, "sources_count": 20, "claims_count": 100, "nodes_count": 80,
        "edges_count": 120, "unresolved_contradictions": 0,
        "coverage_estimate": 0.88, "information_gain": 0.05,
        "previous_information_gain": 0.05, "plateau_iterations": 4,
        "gaps": [], "max_iterations": 8, "elapsed_time_minutes": 6.0,
        "max_research_time_minutes": 24,
    }
    base.update(overrides)
    return KnowledgeState(**base)  # type: ignore[arg-type]

def test_deep_policy_holds_a_plateau_open_until_six_iterations() -> None:
    deep = DecisionEngine("deep", policy=get_depth_profile("deep").stop_policy)
    action, _ = deep.select_action(_plateaued_state(iteration=4))
    assert action == ActionType.SEARCH

def test_standard_policy_converges_at_four_of_five() -> None:
    standard = DecisionEngine("std", policy=get_depth_profile("standard").stop_policy)
    action, _ = standard.select_action(_plateaued_state(iteration=4, max_iterations=5))
    assert action == ActionType.STOP
```

- [ ] **Step 2: Run to verify it fails**: `deep.select_action` returns STOP because the default policy has no floor.

- [ ] **Step 3: Implement**: build `DEFAULT_STOP_POLICY` from the existing constants, store `self.policy = policy or DEFAULT_STOP_POLICY`, replace each constant with `self.policy.<field>`, and gate converging and diminishing rules on `state.iteration >= max(3, self.policy.min_iterations)` and stagnation on `max(2, self.policy.min_iterations)`.

- [ ] **Step 4: Run `tests/test_decision_engine.py -q`**, expected PASS including the unchanged V1 table.

- [ ] **Step 5: Commit.**

---

### Task 3: Orchestrator applies the profile's policy and LLM budget

**Files:**
- Modify: `backend/app/services/research_orchestrator.py`
- Test: `backend/tests/test_memory_loop_wiring.py` (existing) plus a policy-wiring assertion in `tests/test_decision_engine.py` is not possible; assert via `DecisionEngine` construction in a new small test in `tests/test_memory_loop_wiring.py`.

**Interfaces:**
- Consumes: `DepthProfile.stop_policy`, `.llm_call_budget`, `.llm_context_char_budget`; `LLMRouter.configure_session`.
- Produces: `SearchAgent` quota from `profile.target_sources * 3`; plateau counter threshold from `stop_policy.novelty_plateau_gain`; `DecisionEngine(self.session_id, policy=profile.stop_policy)`.

- [ ] **Step 1: Write the failing test** asserting `get_depth_profile("deep").stop_policy.min_iterations == 6` is reachable from the orchestrator's module (import wiring) is weak; instead test `_next_query`/loop wiring is out of scope. Use the router test in Task 4 as the budget proof and an orchestrator source assertion is not a test. Skip a new test here and rely on Task 4's router tests plus the existing loop tests.

- [ ] **Step 2: Implement** in `_run`: `stop_policy = profile.stop_policy`; `search_agent = SearchAgent(self.session_id, max_queries=max(session.min_sources_required, profile.target_sources) * 3)`; `llm_router.configure_session(...)` before the first search; use `stop_policy.novelty_plateau_gain` in the plateau counter; construct `DecisionEngine(self.session_id, policy=stop_policy)`.

- [ ] **Step 3: Run `pytest tests/test_memory_loop_wiring.py tests/test_orchestrator_facet_targeting.py -q`**, expected PASS.

- [ ] **Step 4: Commit.**

---

### Task 4: Per-session LLM budget override in the router

**Files:**
- Modify: `backend/app/integrations/llm_router.py`
- Test: `backend/tests/test_resilience_and_auth.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `LLMRouter.configure_session(session_id, *, max_calls: int, max_context_chars: int) -> None`; `usage()` returns the session's effective maxima.

- [ ] **Step 1: Write the failing test**

```python
def test_configure_session_overrides_the_call_and_context_budgets() -> None:
    from app.api.errors import SessionBudgetExceededError
    from app.integrations.llm_router import llm_router

    llm_router.reset()
    llm_router.configure_session("budgeted", max_calls=2, max_context_chars=100)
    assert llm_router.usage("budgeted")["max_calls"] == 2
    assert llm_router.usage("budgeted")["max_context_chars"] == 100
    with pytest.raises(SessionBudgetExceededError):
        llm_router._reserve("budgeted", "x" * 200, None)
    llm_router.reset()
```

- [ ] **Step 2: Run**: FAIL with `AttributeError: 'LLMRouter' object has no attribute 'configure_session'`.

- [ ] **Step 3: Implement**: add optional `max_calls`/`max_context_chars` to `_SessionState`, helper properties on the router, use them in `_reserve`, `_routing_context` and `usage`, and add `configure_session`.

- [ ] **Step 4: Run `pytest tests/test_resilience_and_auth.py tests/test_rate_limiting.py -q`**, expected PASS.

- [ ] **Step 5: Commit.**

---

### Task 5: API floors the time budget to the depth and the UI agrees

**Files:**
- Modify: `backend/app/api/schemas/research.py`, `frontend/components/research/ResearchForm.tsx`, `frontend/components/research/ResearchDashboard.tsx`
- Test: `backend/tests/test_additional_endpoints.py`

- [ ] **Step 1: Write the failing test**

```python
@pytest.mark.asyncio
async def test_time_budget_is_lifted_to_the_depth_floor(client: AsyncClient) -> None:
    """A deep request asking for 10 minutes runs with the deep budget (30)."""
    res = await client.post(
        "/api/research/start",
        json={
            "question": "Which grid-scale storage chemistries survive 2030 cost curves?",
            "depth": "deep",
            "max_research_time_minutes": 10,
        },
        headers={"X-API-Key": "dev_api_key_jev_ikf_2026"},
    )
    assert res.status_code == 201
    assert res.json()["max_research_time_minutes"] == 24
```

- [ ] **Step 2: Run**: fails with 422 (`le=10`) or 10.

- [ ] **Step 3: Implement**: import `resolve_time_budget_minutes`, add a `model_validator(mode="after")` that lifts `max_research_time_minutes`, raise `le` to 30, default 12; update `estimated_time_seconds` expectation in `test_session_response_exposes_depth_profile` to 1800; in the form send 6/14/30 and update the depth copy to `~6 min`, `~14 min`, `~30 min`; in the dashboard clamp to 30.

- [ ] **Step 4: Run `pytest tests/test_additional_endpoints.py tests/test_api_endpoints.py -q`**, expected PASS.

- [ ] **Step 5: Commit.**

---

### Task 6: Remove every em and en dash from the frontend

**Files:** every `.ts`/`.tsx` under `frontend` that contains U+2014 or U+2013 (about 70 lines across 24 files; next-dev generated `AGENTS.md` excluded).

- [ ] **Step 1: Count**: `grep -rn $'\u2014\|\u2013' frontend --include='*.ts' --include='*.tsx'` must return nothing at the end of the task.
- [ ] **Step 2: Replace** each occurrence with context-appropriate punctuation: `SCAR — X` becomes `SCAR: X`; `404 — Page Not Found` becomes `404: Page Not Found`; clause appends become `,` or `;` or `:` and a new sentence where a colon would read as a label; placeholder `"—"` becomes `"-"`; `0–1` becomes `0 to 1`.
- [ ] **Step 3: Verify** `grep` finds zero, `npx tsc --noEmit`, `npx eslint .` and `npm test` pass.
- [ ] **Step 4: Commit.**

---

### Task 7: Close the todo and record the calibration

**Files:** `.planning/todos/2026-09-27-calibrate-stop-heuristics.md`, `.planning/todos/README.md`, `.planning/STATE.md`, `.planning/ROADMAP.md`.

- [ ] Set the todo `status: done` with the measured curves and frozen thresholds in a new **Outcome** section; flip the README row to done; add a Verified row per gate and an Open-thread note that the budgets now scale with depth.
- [ ] Run the full backend suite (`pytest -q`, `ruff check app`, `mypy app`) and commit.
