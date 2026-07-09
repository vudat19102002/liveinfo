# Observability And Integration Hardening Review Summary

Date: 2026-04-08

## Purpose

This document summarizes the observability and integration hardening batch that followed the scale-architecture work. It is written as a handoff/review note for architecture review.

## Scope

This batch implemented the approved design and plan from:

- `docs/superpowers/specs/2026-04-08-observability-integration-hardening-design.md`
- `docs/superpowers/plans/2026-04-08-observability-integration-hardening-implementation.md`

Files changed in scope:

- `src/automation/tasks.py`
- `src/processors/pipeline.py`
- `src/processors/clients/claude.py`
- `src/processors/tasks.py`
- `tests/test_automation_dispatch_integration.py`
- `tests/test_pipeline_observability.py`
- `tests/test_claude_rate_limit_integration.py`
- `tests/test_processor_tasks.py`

## What Was Added

### 1. Automation dispatch observability

Added structured logs in `src/automation/tasks.py`:

- `automation.dispatch_started`
- `automation.dispatch_package`
- `automation.dispatch_completed`

These events now expose:

- package scan summary
- per-package dispatch order
- per-package countdown
- total number of dispatched packages

### 2. Processor checkpoint lifecycle observability

Added structured logs in `src/processors/pipeline.py`:

- `processor.processing_record_created`
- `processor.resume_from_checkpoint`
- `processor.summary_checkpoint_saved`
- `processor.standards_checkpoint_saved`
- `processor.edit_checkpoint_saved`
- `processor.processing_finalized`

These events now expose:

- `package_id`
- `raw_article_id`
- `processed_article_id`
- `processing_stage`
- stage-specific fields where relevant

### 3. Claude limiter/provider observability

Added structured logs in `src/processors/clients/claude.py`:

- `claude.rate_limit_acquired`
- `claude.rate_limit_exhausted`
- `claude.provider_429_mapped`

These events now expose:

- `stage`
- `provider`
- `model`
- `request_tokens`

### 4. Task lifecycle observability

Added structured logs in `src/processors/tasks.py`:

- `processor.task_started`
- `processor.task_rate_limited`
- `processor.task_finished`

These events now expose:

- `package_id`
- task result summary on successful completion

## Additional Bugs Found And Fixed During Review

Architecture/code-quality review uncovered three real integration bugs during implementation. These were fixed in the same batch.

### Bug 1: Dispatch countdown could move backward

Problem:

- In `src/automation/tasks.py`, the original countdown formula used:
  - `index * automation_stagger_base_seconds + jitter`
- With default settings, jitter could exceed the stagger base, which allowed a later package to be scheduled earlier than a previous package.

Fix:

- Countdown generation is now clamped to be non-decreasing across dispatched packages.

Impact:

- Prevents accidental dispatch reordering under real jitter values.

### Bug 2: `RateLimitExceeded` was swallowed by Claude public methods

Problem:

- `src/processors/clients/claude.py` correctly raised `RateLimitExceeded` inside `_generate()`.
- But `summarize()`, `check_standards()`, `edit()`, and `evaluate_content_filters()` caught generic `Exception` and silently fell back.
- That prevented `process_package` Celery autoretry from activating.

Fix:

- Public Claude methods now explicitly:
  - `except RateLimitExceeded: raise`
- Generic exceptions still use the existing fallback behavior.

Impact:

- Celery autoretry/backoff can now react to true rate-limit events.

### Bug 3: Retry attempts were blocked by idempotency lock

Problem:

- `src/processors/tasks.py` used an idempotency key based only on `package_id`.
- When Celery retried after `RateLimitExceeded`, the retry reused the same key and was skipped as a duplicate.

Fix:

- The idempotency key now includes retry attempt state:
  - `process_package:{package_id}:attempt:{retry_attempt}`

Impact:

- Initial duplicate suppression still works.
- Legitimate retry attempts are no longer blocked.

## Tests Added

### `tests/test_automation_dispatch_integration.py`

Covers:

- dispatch lifecycle events
- per-package dispatch payloads
- monotonic countdown behavior
- no per-package dispatch event when no new raw input exists

### `tests/test_pipeline_observability.py`

Covers:

- processing record creation event
- resume-from-checkpoint event
- summary checkpoint event
- standards checkpoint event
- edit checkpoint event
- finalize event for pending/rejected paths

### `tests/test_claude_rate_limit_integration.py`

Covers:

- limiter runs before provider request
- limiter denial does not call provider
- provider `429` maps to `RateLimitExceeded`
- limiter/provider observability events
- public-method regression that ensures `RateLimitExceeded` is re-raised instead of swallowed

### `tests/test_processor_tasks.py`

Covers:

- task started event
- task finished event
- task rate-limited event
- retry-aware idempotency key behavior

## Verification Evidence

Focused verification:

```bash
.venv/bin/python -m pytest \
  tests/test_automation_tasks.py \
  tests/test_automation_dispatch_integration.py \
  tests/test_processors.py \
  tests/test_pipeline_observability.py \
  tests/test_rate_limit.py \
  tests/test_claude_rate_limit_integration.py \
  tests/test_processor_tasks.py -q
```

Result:

- `46 passed, 1 warning`

Lint:

```bash
.venv/bin/ruff check \
  src/automation/tasks.py \
  src/processors/pipeline.py \
  src/processors/clients/claude.py \
  src/processors/tasks.py \
  tests/test_automation_dispatch_integration.py \
  tests/test_pipeline_observability.py \
  tests/test_claude_rate_limit_integration.py \
  tests/test_processor_tasks.py
```

Result:

- `All checks passed!`

Full regression:

```bash
.venv/bin/python -m pytest -q
```

Result:

- `197 passed, 1 warning`

Runtime smoke:

```bash
docker compose up -d --build --force-recreate app celery-worker celery-beat telegram-bot pgbouncer
docker compose ps
curl -s http://localhost:8000/ops/queue-overview | python3 -m json.tool
```

Result:

- services booted successfully
- queue overview remained readable
- no runtime boot regression from observability changes

## Architecture Assessment

This batch is architecture-safe and low-risk:

- no schema changes
- no API contract changes
- no business-rule changes
- no queue topology change

The main value of the batch is:

- better runtime visibility
- stronger regression protection
- correction of three real integration bugs that were not obvious before review

## Residual Risks

There are no known blockers remaining in this batch, but a few testing gaps remain by design:

- observability tests use in-memory recorders, not the full structlog processor/output pipeline
- task tests call `.run()` directly, not a full Celery worker retry cycle
- retry-aware idempotency is covered by unit-style regression testing, not end-to-end worker retry execution

These are acceptable residual gaps for the current scope because:

- the batch goal was observability and integration hardening, not full runtime logging infrastructure validation
- all critical control-flow boundaries are now covered
- runtime smoke remained healthy after the changes

## Final Status

Status: Complete

Outcome:

- observability hardening: complete
- integration test hardening: complete
- review-discovered integration bugs: fixed
- focused verification: passed
- full regression: passed
- runtime smoke: passed
