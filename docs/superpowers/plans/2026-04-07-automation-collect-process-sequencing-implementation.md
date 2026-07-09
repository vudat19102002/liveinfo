# Automation Collect-Process Sequencing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make one automation scheduler cycle collect new raw articles and immediately process only the packages that actually received new raw data.

**Architecture:** Add a dedicated automation orchestration task for scheduled runtime mode, keep manual collector/processor tasks intact, and teach the collector aggregate path to report which packages inserted new raw rows. Beat will trigger the orchestration task instead of racing separate collect and process jobs on the same cadence.

**Tech Stack:** Python 3.11, Celery, SQLAlchemy async ORM, pytest, FastAPI project structure, Docker runtime

---

## File Map

- Create: `src/automation/__init__.py` — marks the new automation task package for Celery autodiscovery.
- Create: `src/automation/tasks.py` — new scheduled orchestration task and internal async runner.
- Modify: `src/collectors/tasks.py` — expose internal aggregate results that include `package_ids_with_new_raw` while preserving existing public task contract.
- Modify: `src/core/celery_app.py` — replace beat entry for `process-all-ready-packages` with the new orchestrated collect/process task and register the new package for autodiscovery.
- Create: `tests/test_automation_tasks.py` — focused tests for the orchestrated cycle and beat schedule entry.
- Modify: `tests/test_collectors.py` — extend aggregate collector tests to assert the richer internal result structure.

### Task 1: Expose collector aggregate results for orchestration

**Files:**
- Modify: `src/collectors/tasks.py`
- Test: `tests/test_collectors.py`

- [ ] **Step 1: Write the failing collector aggregate test**

Add this test near the existing `test_collect_all_active_packages_skips_paused_fields` in `tests/test_collectors.py`:

```python
@pytest.mark.asyncio
async def test_collect_all_active_packages_reports_packages_with_new_raw(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_package = Package(name="First", description="Collect me", is_active=True, is_paused=False)
    second_package = Package(name="Second", description="Collect me too", is_active=True, is_paused=False)
    session.add_all([first_package, second_package])
    await session.commit()
    await session.refresh(first_package)
    await session.refresh(second_package)

    class _SessionContext:
        async def __aenter__(self) -> AsyncSession:
            return session

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

    async def fake_collect_package_async(package_id: int) -> dict[str, int]:
        if package_id == first_package.id:
            return {"package_id": package_id, "collected": 2}
        return {"package_id": package_id, "collected": 0}

    monkeypatch.setattr(collector_tasks, "AsyncSessionLocal", lambda: _SessionContext())
    monkeypatch.setattr(collector_tasks, "_collect_package_async", fake_collect_package_async)

    result = await collector_tasks._collect_all_active_packages_internal_async()

    assert result == {
        "packages_checked": 2,
        "collected": 2,
        "package_ids_with_new_raw": [first_package.id],
    }
```

- [ ] **Step 2: Run the collector test to verify it fails**

Run:

```bash
.venv/bin/python -m pytest tests/test_collectors.py::test_collect_all_active_packages_reports_packages_with_new_raw -q
```

Expected: FAIL because `_collect_all_active_packages_internal_async` does not exist yet.

- [ ] **Step 3: Add the minimal collector aggregate implementation**

Update `src/collectors/tasks.py` so the existing public task keeps returning `{"packages": ..., "collected": ...}`, but the new internal helper returns the richer structure for automation:

```python
async def _collect_all_active_packages_internal_async() -> dict[str, object]:
    async with AsyncSessionLocal() as session:
        result = await session.scalars(
            select(Package.id).where(
                Package.is_active.is_(True),
                Package.is_paused.is_(False),
            )
        )
        package_ids = list(result.all())

    total_collected = 0
    package_ids_with_new_raw: list[int] = []
    for package_id in package_ids:
        collect_result = await _collect_package_async(package_id)
        collected = int(collect_result["collected"])
        total_collected += collected
        if collected > 0:
            package_ids_with_new_raw.append(package_id)

    return {
        "packages_checked": len(package_ids),
        "collected": total_collected,
        "package_ids_with_new_raw": package_ids_with_new_raw,
    }


async def _collect_all_active_packages_async() -> dict[str, int]:
    result = await _collect_all_active_packages_internal_async()
    return {
        "packages": int(result["packages_checked"]),
        "collected": int(result["collected"]),
    }
```

- [ ] **Step 4: Update the existing collector aggregate test expectation**

Keep the current `test_collect_all_active_packages_skips_paused_fields` in `tests/test_collectors.py`, but leave its assertion on the public helper as:

```python
assert result == {"packages": 1, "collected": 1}
```

This confirms backward compatibility for the legacy aggregate collector task.

- [ ] **Step 5: Run collector tests to verify they pass**

Run:

```bash
.venv/bin/python -m pytest tests/test_collectors.py::test_collect_all_active_packages_skips_paused_fields tests/test_collectors.py::test_collect_all_active_packages_reports_packages_with_new_raw -q
```

Expected: `2 passed`

- [ ] **Step 6: Commit**

```bash
git add src/collectors/tasks.py tests/test_collectors.py
git commit -m "feat: expose collector aggregate results for automation"
```

### Task 2: Add the orchestrated automation task and wire beat to it

**Files:**
- Create: `src/automation/__init__.py`
- Create: `src/automation/tasks.py`
- Modify: `src/core/celery_app.py`
- Test: `tests/test_automation_tasks.py`

- [ ] **Step 1: Write the failing orchestration tests**

Create `tests/test_automation_tasks.py` with these focused tests:

```python
import pytest

from src.automation import tasks as automation_tasks
from src.core.celery_app import celery_app


@pytest.mark.asyncio
async def test_collect_and_process_active_packages_only_processes_packages_with_new_raw(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    processed_package_ids: list[int] = []

    async def fake_collect() -> dict[str, object]:
        return {
            "packages_checked": 3,
            "collected": 5,
            "package_ids_with_new_raw": [7, 9],
        }

    async def fake_process_package(package_id: int) -> dict[str, int]:
        processed_package_ids.append(package_id)
        return {
            "package_id": package_id,
            "processed": 1,
            "saved": 1,
            "rejected": 0,
            "skipped": 0,
        }

    monkeypatch.setattr(automation_tasks, "_collect_all_active_packages_internal_async", fake_collect)
    monkeypatch.setattr(automation_tasks, "_process_package_async", fake_process_package)

    result = await automation_tasks._collect_and_process_active_packages_async()

    assert processed_package_ids == [7, 9]
    assert result == {
        "packages_checked": 3,
        "packages_with_new_raw": 2,
        "collected": 5,
        "processed_packages": 2,
        "processed": 2,
        "saved": 2,
        "rejected": 0,
        "skipped": 0,
    }


@pytest.mark.asyncio
async def test_collect_and_process_active_packages_skips_processing_when_no_new_raw(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_collect() -> dict[str, object]:
        return {
            "packages_checked": 1,
            "collected": 0,
            "package_ids_with_new_raw": [],
        }

    async def fail_process_package(_package_id: int) -> dict[str, int]:
        raise AssertionError("process_package should not be called")

    monkeypatch.setattr(automation_tasks, "_collect_all_active_packages_internal_async", fake_collect)
    monkeypatch.setattr(automation_tasks, "_process_package_async", fail_process_package)

    result = await automation_tasks._collect_and_process_active_packages_async()

    assert result == {
        "packages_checked": 1,
        "packages_with_new_raw": 0,
        "collected": 0,
        "processed_packages": 0,
        "processed": 0,
        "saved": 0,
        "rejected": 0,
        "skipped": 0,
    }


def test_collect_and_process_task_registered_in_beat_schedule() -> None:
    assert celery_app.conf.beat_schedule["collect-and-process-active-packages"]["task"] == (
        "automation.collect_and_process_active_packages"
    )
    assert "process-all-ready-packages" not in celery_app.conf.beat_schedule
```

- [ ] **Step 2: Run the automation tests to verify they fail**

Run:

```bash
.venv/bin/python -m pytest tests/test_automation_tasks.py -q
```

Expected: FAIL because `src.automation.tasks` and the new beat entry do not exist yet.

- [ ] **Step 3: Add the minimal orchestration task module**

Create `src/automation/__init__.py`:

```python
"""Automation task package."""
```

Create `src/automation/tasks.py`:

```python
from __future__ import annotations

import asyncio

from src.collectors.tasks import _collect_all_active_packages_internal_async
from src.core.celery_app import celery_app
from src.core.db import AsyncSessionLocal
from src.core.idempotency import acquire_once
from src.core.logging_utils import bind_context
from src.processors.pipeline import process_package as run_process_package


async def _process_package_async(package_id: int) -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        return await run_process_package(session, package_id)


async def _collect_and_process_active_packages_async() -> dict[str, int]:
    collect_result = await _collect_all_active_packages_internal_async()
    package_ids = list(collect_result["package_ids_with_new_raw"])

    totals = {"processed": 0, "saved": 0, "rejected": 0, "skipped": 0}
    for package_id in package_ids:
        result = await _process_package_async(int(package_id))
        totals["processed"] += result["processed"]
        totals["saved"] += result["saved"]
        totals["rejected"] += result["rejected"]
        totals["skipped"] += result["skipped"]

    return {
        "packages_checked": int(collect_result["packages_checked"]),
        "packages_with_new_raw": len(package_ids),
        "collected": int(collect_result["collected"]),
        "processed_packages": len(package_ids),
        "processed": totals["processed"],
        "saved": totals["saved"],
        "rejected": totals["rejected"],
        "skipped": totals["skipped"],
    }


@celery_app.task(name="automation.collect_and_process_active_packages")
def collect_and_process_active_packages() -> dict[str, int]:
    bind_context(
        task_id=str(collect_and_process_active_packages.request.id)
        if collect_and_process_active_packages.request
        else None
    )
    if not acquire_once("collect_and_process_active_packages", ttl_seconds=300):
        return {"processed": 0, "skipped": 1}
    return asyncio.run(_collect_and_process_active_packages_async())
```

- [ ] **Step 4: Wire Celery beat and autodiscovery to the new task**

Update `src/core/celery_app.py` so beat and autodiscovery include the new automation package:

```python
celery_app.conf.beat_schedule = {
    "collect-and-process-active-packages": {
        "task": "automation.collect_and_process_active_packages",
        "schedule": 30.0 * 60,
    },
    "publish-approved": {
        "task": "publishers.publish_approved",
        "schedule": 60.0 * 60,
    },
}
```

and add the package here:

```python
celery_app.autodiscover_tasks(
    packages=[
        "src.automation",
        "src.collectors",
        "src.processors",
        "src.publishers",
    ],
    force=True,
)
```

- [ ] **Step 5: Run automation tests to verify they pass**

Run:

```bash
.venv/bin/python -m pytest tests/test_automation_tasks.py -q
```

Expected: `3 passed`

- [ ] **Step 6: Commit**

```bash
git add src/automation/__init__.py src/automation/tasks.py src/core/celery_app.py tests/test_automation_tasks.py
git commit -m "feat: orchestrate collect and process in one automation cycle"
```

### Task 3: Protect compatibility and verify the targeted runtime behavior

**Files:**
- Modify: `tests/test_processors.py`
- Test: `tests/test_collectors.py`
- Test: `tests/test_automation_tasks.py`

- [ ] **Step 1: Add a compatibility test for manual processor behavior**

Extend `tests/test_processors.py` with a test that keeps `process_all_ready_packages` behavior unchanged for manual calls:

```python
@pytest.mark.asyncio
async def test_process_all_ready_packages_still_processes_active_packages_with_pending_raw(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active_package = await _create_package(session, name="Manual processor package", is_active=True, is_paused=False)
    processed_package_ids: list[int] = []

    async def fake_has_unprocessed_raw_articles(*_args, **_kwargs) -> bool:
        return True

    async def fake_process_package(_session: AsyncSession, package_id: int, **_kwargs) -> dict[str, int]:
        processed_package_ids.append(package_id)
        return {"package_id": package_id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}

    monkeypatch.setattr(pipeline, "_package_has_unprocessed_raw_articles", fake_has_unprocessed_raw_articles)
    monkeypatch.setattr(pipeline, "process_package", fake_process_package)

    result = await pipeline.process_all_ready_packages(session)

    assert processed_package_ids == [active_package.id]
    assert result["packages"] == 1
    assert result["processed"] == 1
```

- [ ] **Step 2: Run the compatibility and orchestration test cluster**

Run:

```bash
.venv/bin/python -m pytest tests/test_collectors.py tests/test_automation_tasks.py tests/test_processors.py -q
```

Expected: PASS with all new sequencing tests green.

- [ ] **Step 3: Run lint on changed runtime files**

Run:

```bash
.venv/bin/ruff check src/automation src/collectors/tasks.py src/core/celery_app.py tests/test_automation_tasks.py tests/test_collectors.py tests/test_processors.py
```

Expected: `All checks passed!`

- [ ] **Step 4: Run the full suite to guard against regressions**

Run:

```bash
.venv/bin/python -m pytest -q
```

Expected: full suite passes, with only the known warning if it still appears.

- [ ] **Step 5: Commit**

```bash
git add tests/test_processors.py
git commit -m "test: cover automation sequencing compatibility"
```

### Task 4: Re-verify Hướng B runtime after the fix

**Files:**
- No repo edits expected in this task

- [ ] **Step 1: Rebuild runtime containers with the new orchestration**

Run:

```bash
docker compose up -d --build --force-recreate app celery-worker celery-beat telegram-bot
```

Expected: rebuilt containers start healthy.

- [ ] **Step 2: Confirm the new beat schedule is live**

Run:

```bash
docker logs --since=2m liveinfo-celery-beat | tail -n 80
```

Expected log includes:

```text
Scheduler: Sending due task collect-and-process-active-packages (automation.collect_and_process_active_packages)
Scheduler: Sending due task publish-approved (publishers.publish_approved)
```

- [ ] **Step 3: Watch one automation cycle and verify same-cycle processing**

Run:

```bash
docker logs --since=5m liveinfo-celery-worker | tail -n 200
curl -s http://localhost:8000/ops/queue-overview | python3 -m json.tool
curl -s \"http://localhost:8000/reviews/pending?field_id=40\" | python3 -m json.tool
curl -s http://localhost:8000/ops/costs/summary | python3 -m json.tool
```

Expected:

- worker logs show `automation.collect_and_process_active_packages`
- collect occurs and processing follows in the same cycle
- queue or pending/rejected counts for field `40` change
- cost summary increases only if AI processing actually ran

- [ ] **Step 4: Record runtime verification notes**

Write down the observed values for:

- raw collected count
- processed count
- pending review count
- rejected count
- estimated cost delta

This is the evidence for the fixed automation flow.
