# Observability And Integration Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Improve operational visibility and strengthen integration safety around the newly added scale-hardening architecture without changing business behavior.

**Architecture:** Add structured observability at the orchestration, processor, Claude rate-limit, and task entry/exit layers. Add integration-focused tests that lock the expected interactions between dispatcher, checkpoint/resume, and limiter behavior. No schema or API contract changes are introduced in this batch.

**Tech Stack:** Python 3.11+, FastAPI, Celery, Redis, PostgreSQL, Async SQLAlchemy 2.0, pytest, structlog

---

## File Map

- Modify: `src/automation/tasks.py`
  - Add structured dispatch lifecycle logs
- Modify: `src/processors/pipeline.py`
  - Add structured checkpoint lifecycle logs
- Modify: `src/processors/clients/claude.py`
  - Add limiter/provider rate-limit logs
- Modify: `src/processors/tasks.py`
  - Add task start/rate-limit/finish logs
- Create: `tests/test_automation_dispatch_integration.py`
  - Integration-style tests for dispatch sequencing and countdown behavior
- Create: `tests/test_pipeline_observability.py`
  - Integration-style tests for checkpoint resume path + logging hooks
- Create: `tests/test_claude_rate_limit_integration.py`
  - Integration-style tests for limiter-before-provider and provider-429 mapping
- Modify: `tests/test_processor_tasks.py`
  - Extend task-level assertions if needed

### Task 1: Automation dispatch observability

**Files:**
- Modify: `src/automation/tasks.py`
- Create: `tests/test_automation_dispatch_integration.py`

- [ ] **Step 1: Write failing dispatch integration tests**

Create `tests/test_automation_dispatch_integration.py` covering:
- dispatch start summary fields are emitted
- each dispatched package includes `package_id`, `countdown`, `dispatch_index`
- countdown remains monotonic when jitter is patched to fixed values
- no dispatch log/event occurs when no package has new raw input

Use monkeypatch and a small in-memory recorder instead of real Celery.

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_automation_dispatch_integration.py -q
```

Expected: initial failure because the observability hooks do not exist yet.

- [ ] **Step 3: Add structured dispatch logs**

In `src/automation/tasks.py`:
- add a module-level `logger = structlog.get_logger(__name__)`
- emit `automation.dispatch_started`
- emit `automation.dispatch_package`
- emit `automation.dispatch_completed`

Keep the current dispatcher behavior unchanged except for observability.

- [ ] **Step 4: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_automation_tasks.py tests/test_automation_dispatch_integration.py -q
```

Expected: dispatcher tests and new observability tests pass.

### Task 2: Processor checkpoint observability

**Files:**
- Modify: `src/processors/pipeline.py`
- Create: `tests/test_pipeline_observability.py`

- [ ] **Step 1: Write failing pipeline observability tests**

Create `tests/test_pipeline_observability.py` covering:
- creating a processing record emits `processor.processing_record_created`
- resuming from `summary_done` emits `processor.resume_from_checkpoint`
- saving summary/standards/edit checkpoints emits the matching events
- finalizing pending/rejected emits `processor.processing_finalized`

Use monkeypatch to replace the module logger with a recorder.

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_pipeline_observability.py -q
```

Expected: failures because the log events are not emitted yet.

- [ ] **Step 3: Add structured checkpoint lifecycle logs**

In `src/processors/pipeline.py`:
- add a module-level `logger = structlog.get_logger(__name__)`
- emit log entries from helper boundaries:
  - `_get_or_create_processing_record()`
  - resume path inside `process_package()`
  - `_persist_summary_checkpoint()`
  - `_persist_standards_checkpoint()`
  - `_persist_edit_checkpoint()`
  - `_finalize_processing_record()`

Do not change the checkpoint semantics.

- [ ] **Step 4: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_processors.py tests/test_pipeline_observability.py -q
```

Expected: no regression in checkpoint behavior and new observability tests pass.

### Task 3: Claude rate-limit observability integration

**Files:**
- Modify: `src/processors/clients/claude.py`
- Create: `tests/test_claude_rate_limit_integration.py`

- [ ] **Step 1: Write failing Claude limiter integration tests**

Create `tests/test_claude_rate_limit_integration.py` covering:
- limiter is called before provider request
- limiter denial raises `RateLimitExceeded` without calling provider
- provider `429` exception maps to `RateLimitExceeded`
- successful quota acquisition emits `claude.rate_limit_acquired`
- limiter denial emits `claude.rate_limit_exhausted`
- provider `429` mapping emits `claude.provider_429_mapped`

Use a fake limiter and a fake anthropic client.

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_claude_rate_limit_integration.py -q
```

Expected: failures because the log hooks and full integration assertions do not exist yet.

- [ ] **Step 3: Add structured limiter/provider logs**

In `src/processors/clients/claude.py`:
- emit `claude.rate_limit_acquired`
- emit `claude.rate_limit_exhausted`
- emit `claude.provider_429_mapped`

Make sure logs include stage/model/token estimate where available.

- [ ] **Step 4: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_rate_limit.py tests/test_claude_rate_limit_integration.py -q
```

Expected: existing limiter tests still pass and new integration tests pass.

### Task 4: Task-level retry observability

**Files:**
- Modify: `src/processors/tasks.py`
- Modify: `tests/test_processor_tasks.py`

- [ ] **Step 1: Write failing task observability tests**

Extend `tests/test_processor_tasks.py` to cover:
- `processor.task_started` emitted with `package_id`
- `processor.task_finished` emitted with result summary
- `processor.task_rate_limited` emitted when underlying pipeline/client raises `RateLimitExceeded`

Use monkeypatch logger recorder and mock pipeline function behavior.

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_processor_tasks.py -q
```

Expected: failures because task observability hooks are missing.

- [ ] **Step 3: Add task lifecycle logs**

In `src/processors/tasks.py`:
- add module-level `logger = structlog.get_logger(__name__)`
- emit `processor.task_started`
- emit `processor.task_finished`
- catch/log/re-raise `RateLimitExceeded` as `processor.task_rate_limited`

Do not disable Celery autoretry behavior.

- [ ] **Step 4: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_processor_tasks.py tests/test_processors.py -q
```

Expected: task observability tests pass and processor tests still pass.

### Task 5: Focused integration verification

**Files:**
- Verify all touched files from Tasks 1-4

- [ ] **Step 1: Run focused observability/integration suite**

Run:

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

Expected: all focused tests pass.

- [ ] **Step 2: Run lint on touched files**

Run:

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

Expected: `All checks passed!`

### Task 6: Full regression verification

- [ ] **Step 1: Run full test suite**

Run:

```bash
.venv/bin/python -m pytest -q
```

Expected: full suite passes.

- [ ] **Step 2: Runtime smoke for service health after code changes**

Run:

```bash
docker compose up -d --build --force-recreate app celery-worker celery-beat telegram-bot pgbouncer
docker compose ps
curl -s http://localhost:8000/ops/queue-overview | python3 -m json.tool
```

Expected:
- services start
- queue overview remains readable
- new observability code does not break runtime boot
