# Documentation

Start here, then follow the path that matches what you need. When two documents
disagree, the order below is the tie-breaker: code and `STATUS.md` win over
planning artifacts.

## Canonical (kept current)

| Document | Audience | Purpose |
|---|---|---|
| [STATUS.md](STATUS.md) | everyone | What is shipped, what is verified, what is left |
| [DEPLOYMENT.md](DEPLOYMENT.md) | operators | Free production deployment walkthrough |
| [ARCHITECTURE.md](ARCHITECTURE.md) | engineers | Services, data model, research loop |
| [REFERENCE.md](REFERENCE.md) | engineers | File-by-file reference of the delivered system |
| [DESIGN.md](DESIGN.md) | frontend | Colour, type, spacing and component rules |
| [ENGINEERING-RULES.md](ENGINEERING-RULES.md) | contributors | Conventions and boundaries |

## Product (original brief)

| Document | Note |
|---|---|
| [product/PRD.md](product/PRD.md) | V1 requirements as written before implementation |
| [product/PHASES.md](product/PHASES.md) | The five-phase delivery plan; all phases are complete |

## History (frozen, do not treat as current)

| Document | Note |
|---|---|
| [history/IMPLEMENTATION-PLAN.md](history/IMPLEMENTATION-PLAN.md) | Original build plan and schema sketch |
| [history/ONBOARDING-2026-09.md](history/ONBOARDING-2026-09.md) | September onboarding notes; superseded by STATUS.md |
| [history/LESSONS.md](history/LESSONS.md) | Lessons from the first implementation pass |
| [history/plans/](history/plans/) | Dated implementation plans |

## Reading paths

- **New contributor:** STATUS → ARCHITECTURE → REFERENCE → ENGINEERING-RULES.
- **Running it locally:** root [README](../README.md) → REFERENCE §backend.
- **Shipping it:** DEPLOYMENT → STATUS for known limitations.
- **Changing the UI:** DESIGN → `frontend/app/globals.css` (the token source).
