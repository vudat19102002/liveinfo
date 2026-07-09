from __future__ import annotations

import pytest

from src.automation import tasks as automation_tasks


class RecordingLogger:
    def __init__(self) -> None:
        self.records: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **fields: object) -> None:
        self.records.append((event, fields))


@pytest.mark.asyncio
async def test_collect_and_process_active_packages_emits_dispatch_lifecycle_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    dispatched: list[tuple[int, float]] = []

    async def fake_collect() -> dict[str, object]:
        return {
            "packages_checked": 4,
            "collected": 6,
            "package_ids_with_new_raw": [11, 13],
        }

    def fake_dispatch(*, package_id: int, countdown: float) -> None:
        dispatched.append((package_id, countdown))

    monkeypatch.setattr(automation_tasks, "logger", logger, raising=False)
    monkeypatch.setattr(automation_tasks, "_collect_all_active_packages_internal_async", fake_collect)
    monkeypatch.setattr(automation_tasks.settings, "automation_stagger_base_seconds", 2.0)
    monkeypatch.setattr(automation_tasks, "_stagger_jitter_seconds", lambda: 0.25)
    monkeypatch.setattr(automation_tasks, "_dispatch_process_package_task", fake_dispatch)

    result = await automation_tasks._collect_and_process_active_packages_async()

    assert result == {
        "packages_checked": 4,
        "packages_with_new_raw": 2,
        "collected": 6,
        "dispatched_packages": 2,
    }
    assert logger.records[0] == (
        "automation.dispatch_started",
        {
            "packages_checked": 4,
            "packages_with_new_raw": 2,
            "collected": 6,
        },
    )
    assert logger.records[1:3] == [
        (
            "automation.dispatch_package",
            {"package_id": 11, "countdown": 0.25, "dispatch_index": 0},
        ),
        (
            "automation.dispatch_package",
            {"package_id": 13, "countdown": 2.25, "dispatch_index": 1},
        ),
    ]
    assert logger.records[3] == (
        "automation.dispatch_completed",
        {
            "packages_checked": 4,
            "packages_with_new_raw": 2,
            "collected": 6,
            "dispatched_packages": 2,
        },
    )
    assert dispatched == [(11, 0.25), (13, 2.25)]


@pytest.mark.asyncio
async def test_collect_and_process_active_packages_logs_monotonic_countdowns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    dispatch_countdowns: list[float] = []
    jitters = iter([1.4, 0.1, 1.3])

    async def fake_collect() -> dict[str, object]:
        return {
            "packages_checked": 5,
            "collected": 8,
            "package_ids_with_new_raw": [21, 22, 23],
        }

    def fake_dispatch(*, package_id: int, countdown: float) -> None:
        _ = package_id
        dispatch_countdowns.append(countdown)

    monkeypatch.setattr(automation_tasks, "logger", logger, raising=False)
    monkeypatch.setattr(automation_tasks, "_collect_all_active_packages_internal_async", fake_collect)
    monkeypatch.setattr(automation_tasks.settings, "automation_stagger_base_seconds", 1.0)
    monkeypatch.setattr(automation_tasks, "_stagger_jitter_seconds", lambda: next(jitters))
    monkeypatch.setattr(automation_tasks, "_dispatch_process_package_task", fake_dispatch)

    await automation_tasks._collect_and_process_active_packages_async()

    package_records = [fields for event, fields in logger.records if event == "automation.dispatch_package"]
    countdowns = [fields["countdown"] for fields in package_records]
    assert countdowns == dispatch_countdowns
    assert countdowns == [1.4, 1.4, 3.3]
    assert countdowns == sorted(countdowns)


@pytest.mark.asyncio
async def test_collect_and_process_active_packages_does_not_emit_package_dispatch_when_no_new_raw(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    dispatch_calls: list[tuple[int, float]] = []

    async def fake_collect() -> dict[str, object]:
        return {
            "packages_checked": 1,
            "collected": 0,
            "package_ids_with_new_raw": [],
        }

    def fake_dispatch(*, package_id: int, countdown: float) -> None:
        dispatch_calls.append((package_id, countdown))

    monkeypatch.setattr(automation_tasks, "logger", logger, raising=False)
    monkeypatch.setattr(automation_tasks, "_collect_all_active_packages_internal_async", fake_collect)
    monkeypatch.setattr(automation_tasks, "_dispatch_process_package_task", fake_dispatch)

    result = await automation_tasks._collect_and_process_active_packages_async()

    assert result == {
        "packages_checked": 1,
        "packages_with_new_raw": 0,
        "collected": 0,
        "dispatched_packages": 0,
    }
    assert dispatch_calls == []
    assert ("automation.dispatch_package", {}) not in logger.records
    assert [event for event, _fields in logger.records if event == "automation.dispatch_package"] == []
    assert logger.records == [
        (
            "automation.dispatch_started",
            {
                "packages_checked": 1,
                "packages_with_new_raw": 0,
                "collected": 0,
            },
        ),
        (
            "automation.dispatch_completed",
            {
                "packages_checked": 1,
                "packages_with_new_raw": 0,
                "collected": 0,
                "dispatched_packages": 0,
            },
        ),
    ]
