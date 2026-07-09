# LiveInfo Scale Architecture Design

## Context

LiveInfo is moving from a small stable deployment to a target operating shape of roughly 400 fields, about 1000 sources, and 24/7 continuous processing. The current system already proves the end-to-end control plane, collection, processing, review, publish, and ops workflows, but the runtime implementation still contains several scale risks that will become production blockers at larger volume.

The system must preserve the existing business rule that raw acquisition data and processed editorial data stay separated:
- `raw_articles` remains the immutable raw/content-ingest side
- `processed_articles` remains the derived processing/review/publish side

## Goals

- Remove the biggest scale bottlenecks before the system grows to hundreds of fields.
- Preserve current business logic and manager-facing workflows.
- Improve resilience against DB overload, Celery load spikes, LLM rate limits, and wasted API spend.
- Reduce operational risk from Telegram spam and move detailed moderation toward the dashboard.

## Non-Goals

- Rewriting the entire platform around a new orchestrator.
- Replacing Celery, Redis, PostgreSQL, FastAPI, or SQLAlchemy.
- Reprocessing all historical records as part of the architectural upgrade.
- Merging `raw_articles` and `processed_articles` or weakening that separation.

## Confirmed Current-State Findings

### 1. Database pushdown is still missing in processor selection

`src/processors/pipeline.py` currently loads all `RawArticle` rows into memory and filters in Python in `_load_pending_raw_articles()`. It also loads all processed raw IDs for a package and subtracts them in Python.

This is acceptable at low volume but will become a major CPU/RAM and latency bottleneck at higher scale.

### 2. Celery sequencing improved, but large-scale dispatch is still too centralized

The old same-tick sequencing issue has already been fixed by introducing `automation.collect_and_process_active_packages`, but that task still collects first and then processes matching packages inline in a single long-running task.

This is a better runtime shape than before, but it is still too centralized for high-scale dispatch and does not yet stagger package-level processing across the queue.

### 3. Global LLM quota control is missing

Claude calls currently rely on client-side retry and timeout behavior, but there is no global quota governor across workers for RPM/TPM. At larger concurrency this creates risk of `429` errors, queue churn, and uncontrolled cost growth.

### 4. AI pipeline checkpointing is missing

`process_package()` still accumulates `pending_records` / `rejected_records` and commits them at the end of the run. A crash after summary/edit work can force repeated AI calls on retry.

### 5. Telegram moderation flow is too chatty for large-volume operation

The current bot still exposes detailed moderation commands and item-by-item interactions. That is workable for a small team and small queue, but it does not scale safely to large review throughput.

## Overall Recommendation

Implement the scale hardening in five phases, but in a risk-driven order:

1. Database query pushdown and DB access hardening
2. AI checkpointing / resumable processing
3. Global LLM rate limiting and retry policy
4. Dispatcher-based staggered processing fan-out
5. Aggregated Telegram alerts with dashboard-first moderation

This order deliberately prioritizes the most likely crash/cost issues before operator-facing ergonomics.

## Phase 1: Database Query Optimization and DB Access Hardening

### Problems addressed

- Python-side filtering of `RawArticle`
- unnecessary memory growth in workers
- excess round-trips and DB pressure at scale
- lack of DB-side support for JSONB package membership queries

### Design

Refactor `_load_pending_raw_articles()` to perform filtering entirely in SQL:
- filter by package membership using JSONB containment against `raw_articles.package_ids`
- exclude already-processed raw rows with `NOT EXISTS` against `processed_articles`
- order in SQL by effective article timestamp
- apply `LIMIT` in SQL

Refactor `_package_has_unprocessed_raw_articles()` to use a lightweight `EXISTS` query instead of loading article objects.

Add migration-backed indexes that support the new query shape:
- GIN index on `raw_articles.package_ids`
- composite index on `processed_articles(package_id, raw_article_id)`
- consider `processed_articles(status, package_id)` if queue/status scans need it

Introduce DB connection strategy settings in config and compose for PgBouncer, but keep worker/event-loop safety intact:
- worker path can continue using `NullPool` when talking through PgBouncer
- API path may use small pooling only if it remains event-loop safe
- PgBouncer should be the primary concurrency valve instead of blindly increasing direct Postgres connections

### Notes

The specialist suggestion to increase SQLAlchemy `pool_size` is directionally understandable but should not be applied mechanically to the current Celery prefork + `asyncio.run()` setup. PgBouncer is the correct first lever here.

## Phase 2: AI Pipeline Checkpointing

### Problems addressed

- repeated AI cost after worker crash or task interruption
- no resumable state between summary, standards, edit, and final status transition

### Design

Extend `processed_articles` to support in-flight processing state. Add a new intermediate status such as `processing` and persistent progress fields that let the pipeline resume without recomputing completed AI stages.

Recommended persisted checkpoint data:
- processing status marker (`processing`)
- stored summary once created
- standards result once completed
- edited content once created
- processing stage marker or equivalent booleans
- processing timestamps / attempt bookkeeping if useful for ops

Rework `process_package()` so each selected raw article follows a resumable state machine:
1. create or load `ProcessedArticle(status='processing')`
2. run summary if missing, store summary, commit
3. run standards if needed and missing, store result, commit
4. run editorial if missing, store edit result, commit
5. run post-edit review if required, then finalize to `pending_review` or `rejected`

On retry, the pipeline must reload an existing `processing` record and continue from the first incomplete step.

## Phase 3: Global LLM Rate Limiter and Retry Policy

### Problems addressed

- uncontrolled parallel LLM traffic
- `429 Too Many Requests`
- retry storms and wasted worker time
- runaway token/cost burn

### Design

Implement a Redis-backed token bucket rate limiter using Lua scripting so quota checks remain atomic across all workers.

Quota dimensions:
- requests per minute (RPM)
- tokens per minute (TPM)

Workflow:
- before a Claude call, worker asks the global limiter for quota
- if quota is available, proceed immediately
- if quota is not available, raise `RateLimitExceeded`

Celery tasks that perform AI work should use task-level autoretry for `RateLimitExceeded` with:
- exponential backoff
- retry jitter
- bounded retry count

Workers must not sit idle with `asyncio.sleep()` waiting for quota. The task should fail fast into Celery retry scheduling so worker slots remain available.

## Phase 4: Dispatcher-Based Staggered Processing

### Problems addressed

- centralized automation task becomes too heavy as field count grows
- potential synchronized load spikes on DB and AI services

### Design

Keep the collect-first orchestration logic, but stop doing all package processing inline in the same automation task.

New shape:
- automation task collects active packages
- determines which packages have fresh raw content
- dispatches one `processors.process_package` subtask per package
- staggers dispatch with per-package countdown and jitter so queue load is spread out

This gives the system a smoother queue profile and smaller failure domains while keeping the improved sequencing that was recently introduced.

The earlier specialist suggestion to inject jitter directly into heavy DB query functions is acceptable only as a minor smoothing tactic. The primary fix should be dispatcher-level staggered subtask fan-out.

## Phase 5: Telegram Aggregated Alerts and Dashboard-First Moderation

### Problems addressed

- Telegram message flood risk
- operational fragility from detailed moderation inside chat

### Design

Move Telegram to a summary/alert channel instead of a detailed moderation surface.

Recommended model:
- periodic aggregate alert, e.g. total new pending items and affected fields per cycle
- links or references directing managers to the web dashboard
- disable or restrict item-by-item moderation commands in production mode

The dashboard remains the primary place for detailed review, edit, approve, and reject actions.

## Rollout Strategy

### Wave 1
- Phase 1 implementation and verification
- verify DB query shape and runtime impact before any LLM orchestration changes

### Wave 2
- Phase 2 + Phase 3
- checkpointing first, then rate limiter, so retries resume efficiently

### Wave 3
- Phase 4 + Phase 5
- smooth queue fan-out and reduce operator-side Telegram risk

### Wave 4
- production-like runtime verification on the real-data sandbox field
- cost/queue/latency observation
- cleanup of remaining ops/deployment rough edges

## Risks and Mitigations

### Risk: SQL query changes regress correctness
Mitigation:
- build query-equivalence tests around package membership, processed exclusion, ordering, and limit behavior

### Risk: checkpointing creates duplicate processed rows
Mitigation:
- enforce idempotent lookup/create semantics for `ProcessedArticle(raw_article_id, package_id)`
- add DB constraint if needed after migration review

### Risk: rate limiter blocks too aggressively
Mitigation:
- ship with configurable limits and explicit observability on granted/denied quota

### Risk: staggered dispatch complicates debugging
Mitigation:
- include task correlation IDs and package IDs in structured logs

### Risk: Telegram changes disrupt current operator habits
Mitigation:
- keep chat stats/alerts first, then progressively deprecate detailed moderation commands behind config

## Success Criteria

This architectural hardening is complete when:
- processor pending-raw selection is DB-driven and no longer loads all raw rows into memory
- worker DB concurrency is controlled through PgBouncer-compatible access patterns
- AI processing resumes from checkpoints instead of repeating completed paid steps
- global LLM quota is enforced across workers with retry behavior handled by Celery
- automation dispatch fans out package processing with staggered queue placement
- Telegram sends aggregated alerts instead of acting as the primary detailed moderation surface
