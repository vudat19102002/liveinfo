# LiveInfo Project Current State

Date: 2026-04-08

## Purpose

This document captures the actual current state of the LiveInfo project as observed directly from the repository, the local runtime, and the latest test runs.

It is intended to reduce confusion between:

- old implementation plans
- stale architectural assumptions
- actual code already present in the repository
- actual runtime behavior on the current machine

## Snapshot Summary

Current high-level assessment:

- backend control-plane and automation architecture have been implemented
- runtime services are currently up and responsive
- Swagger/OpenAPI is reachable at `http://localhost:8000/docs`
- full test suite is currently green
- current full suite result is:
  - `197 passed`
  - `0 failed`
  - `1 warning`

This means the system is both running and back to a clean automated regression state, aside from the known warning noted below.

## Repository State

Workspace:

- `/Users/rolex1509/My_Projects/LiveInfo_MobiFone/dichvu_liveInfo`

Git state:

- repository exists locally
- branch state currently reports:
  - `No commits yet on main`
- many files are still untracked from Git's perspective

Implication:

- the project has real code and real runtime behavior
- but Git history is not yet a trustworthy source of delivery milestones
- code-state must be verified from files and runtime, not inferred from commit history

## Implemented Backend Areas

The following areas are present in code and should be considered implemented at backend/API level.

### 1. Field setup workspace

Present under `src/fields/`:

- `src/fields/schedule_service.py`
- `src/fields/source_service.py`
- `src/fields/readiness.py`
- `src/fields/schemas.py`
- `src/fields/router.py`
- `src/fields/service.py`

Associated persistence models are also present:

- `src/core/models/field_source.py`
- `src/core/models/schedule_slot.py`

Operator documentation is also present:

- `docs/field-setup-guide.md`

This means the earlier implementation plan for field setup is no longer just a plan. Its core files already exist in the repo.

### 2. Automation orchestration

Present under:

- `src/automation/tasks.py`

Observed characteristics:

- automation dispatch exists
- staggered process-package dispatch exists
- countdown clamp exists to prevent backward scheduling when jitter exceeds stagger base

### 3. Processing pipeline

Present under:

- `src/processors/pipeline.py`
- `src/processors/tasks.py`
- `src/processors/clients/claude.py`

Observed characteristics:

- SQL pushdown exists for pending raw article loading
- checkpoint/resume processing flow exists
- task-level retry handling exists
- Redis-backed rate-limiter support exists
- structured observability hooks were added in this batch

### 4. Scale-hardening support

Observed related files include:

- `src/core/rate_limit.py`
- `src/core/db.py`
- `src/core/config.py`
- `docker-compose.yml`
- PgBouncer is wired into runtime

## Runtime State

Current running services from `docker compose ps`:

- `liveinfo-app`
- `liveinfo-celery-worker`
- `liveinfo-celery-beat`
- `liveinfo-postgres`
- `liveinfo-redis`
- `liveinfo-pgbouncer`
- `liveinfo-telegram-bot`

Observed runtime health:

- app is up
- worker is up
- beat is up
- Postgres is healthy
- Redis is up
- PgBouncer is healthy

## Web/API Access State

Current web/API endpoints:

- root:
  - `http://localhost:8000/`
  - returns `404 Not Found`
- Swagger UI:
  - `http://localhost:8000/docs`
  - reachable

Interpretation:

- the backend service is running
- there is no product homepage mounted at `/`
- this project currently exposes a backend/API service, not a finished manager web UI

## Current Runtime Data Signals

Current queue snapshot includes at least:

- field `1`:
  - `pending_review: 0`
  - `published: 4`
  - `rejected: 107`
- field `40`:
  - `pending_review: 5`
  - `published: 15`
  - `rejected: 0`

Interpretation:

- the runtime has already processed and published real or test data
- queue state is readable and the API endpoint is functioning

## Current Configuration State

Important `.env` flags currently observed:

- `TELEGRAM_AGGREGATED_ALERTS_ONLY=true`
- `AI_RATE_LIMIT_ENABLED=true`

Important implication:

- local runtime is currently closer to a production-like mode than a permissive development mode for Telegram behavior
- this matters when interpreting bot tests and Telegram command behavior

## Current Test State

### Focused and historical observations

This repository previously had successful focused verification for recent architecture batches, but the current reality check must be based on the latest execution.

### Latest full test result

Latest observed command:

```bash
.venv/bin/python -m pytest -q
```

Latest observed result:

- `197 passed`
- `0 failed`
- `1 warning`

### Telegram test mismatch that existed during review

During an earlier verification pass, the only failing cluster was in:

- `tests/test_bot.py`

Root cause:

- some tests still assumed manual Telegram moderation mode
- local runtime/config was already aligned with production-style Telegram behavior
- `.env` currently includes:
  - `TELEGRAM_AGGREGATED_ALERTS_ONLY=true`

Resolution:

- bot tests were updated so the manual moderation expectations explicitly run in manual Telegram mode
- production-mode Telegram tests were kept intact

Current state:

- `tests/test_bot.py` is green
- full suite is green again

## What Is Stable Right Now

Based on repo and runtime inspection, the following are stable enough to call materially implemented:

- field setup backend
- source validation and schedule validation backend
- readiness evaluation backend
- activation/pause APIs
- automation dispatch layer
- processing pipeline hardening
- rate-limit and retry plumbing
- runtime service wiring through Docker
- PgBouncer presence in runtime
- API accessibility through Swagger

## What Is Not Fully Settled

The following are not fully settled:

### 1. Product UI completeness

There is still no completed manager-facing product UI mounted at `/`.

Current state:

- backend/API exists
- docs/Swagger exists
- dashboard/web product experience is still incomplete

### 2. Git hygiene / delivery history

Current state:

- repository has no meaningful commit history yet
- many files are untracked

This makes delivery tracking and milestone audit harder than it should be.

## Known Documents That Reflect Current Work

These documents exist and reflect significant recent work:

- `docs/2026-04-08-observability-integration-hardening-review-summary.md`
- `docs/2026-04-08-full-system-real-data-test-handoff.md`
- `docs/scale-architecture-rollout-checklist.md`
- `docs/runtime-test-checklist.md`
- `docs/field-setup-guide.md`

## Current Reality-Based Conclusion

The current project is best described as:

- a substantially implemented backend/control-plane system
- with real runtime services running
- with major scale-hardening work already present
- with a fully green automated test suite at the time of this snapshot
- and without a complete manager-facing product UI

In short:

- backend and runtime are materially real
- the repository is in a much cleaner engineering state than the earlier mid-review snapshot
- the biggest remaining gap is product completeness, not active regression noise

## Recommended Next Steps

Recommended priority order from the current state:

1. decide whether Telegram moderation remains supported or is officially dashboard-only
2. continue manager-facing UI/dashboard work if the goal is self-service product completeness
3. improve Git hygiene and milestone traceability
