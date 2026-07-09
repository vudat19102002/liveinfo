import pytest

from src.automation import tasks as automation_tasks
from src.core.celery_app import celery_app


@pytest.mark.asyncio
async def test_collect_and_process_active_packages_dispatches_staggered_package_subtasks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatched_calls: list[tuple[dict[str, int], float]] = []

    async def fake_collect() -> dict[str, object]:
        return {
            "packages_checked": 3,
            "collected": 5,
            "package_ids_with_new_raw": [7, 9],
        }

    def fake_apply_async(*, kwargs: dict[str, int], countdown: float) -> None:
        dispatched_calls.append((kwargs, countdown))

    monkeypatch.setattr(automation_tasks, "_collect_all_active_packages_internal_async", fake_collect)
    monkeypatch.setattr(automation_tasks.settings, "automation_stagger_base_seconds", 2.0)
    monkeypatch.setattr(automation_tasks, "_stagger_jitter_seconds", lambda: 0.25)
    monkeypatch.setattr(automation_tasks, "_dispatch_process_package_task", lambda *, package_id, countdown: fake_apply_async(kwargs={"package_id": package_id}, countdown=countdown))

    result = await automation_tasks._collect_and_process_active_packages_async()

    assert dispatched_calls == [
        ({"package_id": 7}, 0.25),
        ({"package_id": 9}, 2.25),
    ]
    assert result == {
        "packages_checked": 3,
        "packages_with_new_raw": 2,
        "collected": 5,
        "dispatched_packages": 2,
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

    def fail_apply_async(*_args, **_kwargs) -> None:
        raise AssertionError("process_package.apply_async should not be called")

    monkeypatch.setattr(automation_tasks, "_collect_all_active_packages_internal_async", fake_collect)
    monkeypatch.setattr(automation_tasks, "_dispatch_process_package_task", lambda *, package_id, countdown: fail_apply_async())

    result = await automation_tasks._collect_and_process_active_packages_async()

    assert result == {
        "packages_checked": 1,
        "packages_with_new_raw": 0,
        "collected": 0,
        "dispatched_packages": 0,
    }


def test_collect_and_process_task_registered_in_beat_schedule() -> None:
    assert celery_app.conf.beat_schedule["collect-and-process-active-packages"]["task"] == (
        "automation.collect_and_process_active_packages"
    )
    assert "process-all-ready-packages" not in celery_app.conf.beat_schedule
