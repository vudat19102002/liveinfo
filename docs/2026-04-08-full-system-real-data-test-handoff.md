# Full System Real-Data Test Handoff

Date: 2026-04-08

## Purpose

This document is a handoff guide for an external architect/reviewer who will validate the LiveInfo system on real data in full automation mode.

It is designed to reduce setup ambiguity, prevent invalid test conclusions, and preserve runtime safety while testing.

## Primary Review Goals

The reviewer should validate:

- full automation runtime on real data
- correctness of the end-to-end flow:
  - collect -> process -> review -> approve -> publish
- safety of retry, idempotency, and rate-limit behavior
- operability of the system under production-like service wiring
- adequacy of current observability for diagnosing runtime issues

## Required Context Documents

Please read these before running tests:

- `docs/scale-architecture-rollout-checklist.md`
- `docs/2026-04-08-observability-integration-hardening-review-summary.md`
- `docs/superpowers/specs/2026-04-08-liveinfo-scale-architecture-design.md`
- `docs/superpowers/plans/2026-04-08-liveinfo-scale-architecture-implementation.md`
- `docs/superpowers/specs/2026-04-08-observability-integration-hardening-design.md`
- `docs/superpowers/plans/2026-04-08-observability-integration-hardening-implementation.md`

## Current Regression Status

Latest observed full-suite state:

- `197 passed`
- `1 warning`

This means the reviewer is receiving the project after the previously observed Telegram bot test mismatch was already reconciled.

## Important Current Architecture Facts

These points matter during review:

- `field_sources` are now connected to collector runtime
- automation dispatch lives in `src/automation/tasks.py`
- dispatch countdown is clamped to be non-decreasing
- `RateLimitExceeded` now bubbles out of public Claude methods
- task-level retry observability exists in `src/processors/tasks.py`
- retry-aware idempotency now includes retry attempt state
- PgBouncer is part of runtime wiring and uses SCRAM-compatible auth

## Services Expected In Runtime

The reviewer should expect these services:

- `app`
- `celery-worker`
- `celery-beat`
- `telegram-bot`
- `postgres`
- `redis`
- `pgbouncer`

## Preconditions Before Real-Data Testing

The reviewer should verify these conditions first.

### 1. Database migration state

```bash
docker exec liveinfo-app alembic current
```

Expected:

- current revision is at `head`

If not:

```bash
docker exec liveinfo-app alembic upgrade head
```

### 2. Rebuild runtime from current code

```bash
docker compose up -d --build --force-recreate app celery-worker celery-beat telegram-bot pgbouncer
```

### 3. Check service health

```bash
docker compose ps
```

Expected:

- all core services are up
- `pgbouncer` is healthy

### 4. Confirm API is responsive

```bash
curl -s http://localhost:8000/ops/queue-overview | python3 -m json.tool
```

## Runtime Notes The Reviewer Must Know

### PgBouncer

- inter-container DB access must use `pgbouncer:5432`
- host-side exposed port may be `6432`, but containers should not use that
- auth mode must remain SCRAM-compatible

If PgBouncer is misconfigured, a likely symptom is:

- authentication or startup failures around password type mismatch

### Rate-limit behavior

The reviewer should be aware:

- true rate-limit signals now surface as `RateLimitExceeded`
- Celery retry should now be able to act on those exceptions
- retry attempts should no longer be blocked by the old idempotency key design

### Dispatcher behavior

The reviewer should be aware:

- automation stagger is controlled in `src/automation/tasks.py`
- dispatch order should not move backward even with jitter

## Recommended Real-Data Test Mode

Use:

- real data
- full automation mode
- production-like service wiring

But to control cost and noise:

- choose one explicitly approved field as the active test field
- pause unrelated fields if broad automation would create waste

This is not a controlled/manual-only test. It is a production-like automation test with deliberate scope control.

## Recommended Test Flow

### Phase A. Confirm baseline runtime state

Run:

```bash
docker compose ps
curl -s http://localhost:8000/ops/fields/readiness | python3 -m json.tool
curl -s http://localhost:8000/ops/queue-overview | python3 -m json.tool
curl -s http://localhost:8000/ops/costs/summary | python3 -m json.tool
```

Check:

- which field(s) are active
- pending review / approved / published counts
- current token/cost baseline

### Phase B. Validate automation scheduling

Run:

```bash
docker logs --since=5m liveinfo-celery-beat | tail -n 200
docker logs --since=5m liveinfo-celery-worker | tail -n 200
```

Check:

- automation task dispatch from beat
- collector activity
- processor task fanout
- publish task activity

### Phase C. Validate collect -> process on real data

Observe:

- new raw articles being collected
- processing results entering the queue
- no obvious retry storm
- no immediate DB/queue spike failure

Useful commands:

```bash
curl -s http://localhost:8000/ops/queue-overview | python3 -m json.tool
curl -s http://localhost:8000/ops/costs/summary | python3 -m json.tool
docker logs --since=10m liveinfo-celery-worker | tail -n 300
```

### Phase D. Validate manager-facing review/publish on real data

Review:

```bash
curl -s "http://localhost:8000/reviews/pending?field_id=<FIELD_ID>" | python3 -m json.tool
curl -s "http://localhost:8000/publishes/approved?field_id=<FIELD_ID>" | python3 -m json.tool
```

Then validate:

- edit content
- approve one article
- publish one approved article
- confirm queue/state changes

### Phase E. Validate rate-limit and retry safety

The reviewer should inspect:

- whether limiter events are visible
- whether rate-limit paths surface as retryable failures
- whether retries are skipped incorrectly
- whether idempotency still suppresses duplicate same-attempt execution

Primary files for reasoning:

- `src/processors/clients/claude.py`
- `src/processors/tasks.py`
- `src/core/rate_limit.py`

### Phase F. Validate observability usefulness

The reviewer should confirm whether logs are sufficient to answer:

- what the dispatcher sent
- which package was resumed from checkpoint
- whether a quota acquisition succeeded or failed
- whether a task was rate-limited
- whether a processing record finalized into `pending_review` or `rejected`

## Questions The Reviewer Should Answer

Please ask the reviewer to give explicit answers to these:

1. Does full automation runtime work correctly on real data?
2. Does the end-to-end path remain correct under production-like wiring?
3. Is retry behavior now technically sound after the rate-limit and idempotency fixes?
4. Is current observability sufficient for 24/7 operations?
5. What remaining risks would block scaling toward hundreds of fields?
6. What issues are still architectural vs. merely polish/operational tuning?

## Known Residual Gaps

The reviewer should know these are already acknowledged:

- observability tests do not validate the full structlog output pipeline
- task tests do not execute a true worker-level retry cycle
- some checks are integration-style but still not full production chaos testing

These are not hidden problems; they are known residual gaps after the current hardening batch.

## Suggested Deliverable From Reviewer

The reviewer should return:

- findings ordered by severity
- architecture concerns separately from implementation bugs
- any disagreement with current design decisions
- explicit go / caution / no-go recommendation for real-data rollout expansion

## Final Reminder

Please do not evaluate this system as if it were still on the pre-hardening architecture.

The following have already changed and should be evaluated in their current form:

- dispatcher placement
- countdown ordering behavior
- rate-limit propagation
- retry-aware idempotency
- observability around automation, processing, Claude, and task lifecycle
