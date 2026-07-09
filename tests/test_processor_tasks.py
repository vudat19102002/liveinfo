from __future__ import annotations

import pytest

from src.core.rate_limit import RateLimitExceeded
from src.processors import tasks


class RecordingLogger:
    def __init__(self) -> None:
        self.records: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **fields: object) -> None:
        self.records.append((event, fields))


class DummySession:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


def test_process_package_task_forwards_optional_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    async def fake_run_process_package(session, package_id, *, raw_limit=None, top_limit=None, economy_mode=False):
        captured["session"] = session
        captured["package_id"] = package_id
        captured["raw_limit"] = raw_limit
        captured["top_limit"] = top_limit
        captured["economy_mode"] = economy_mode
        return {"package_id": package_id, "processed": 0, "saved": 0, "rejected": 0, "skipped": 0}

    monkeypatch.setattr(tasks, "acquire_once", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(tasks, "bind_context", lambda **_kwargs: None)
    monkeypatch.setattr(tasks, "AsyncSessionLocal", lambda: DummySession())
    monkeypatch.setattr(tasks, "run_process_package", fake_run_process_package)

    result = tasks.process_package.run(7, raw_limit=2, top_limit=1, economy_mode=True)

    assert result == {"package_id": 7, "processed": 0, "saved": 0, "rejected": 0, "skipped": 0}
    assert captured["package_id"] == 7
    assert captured["raw_limit"] == 2
    assert captured["top_limit"] == 1
    assert captured["economy_mode"] is True


def test_process_package_task_emits_started_and_finished_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    logger = RecordingLogger()

    async def fake_run_process_package(session, package_id, *, raw_limit=None, top_limit=None, economy_mode=False):
        _ = (session, raw_limit, top_limit, economy_mode)
        return {"package_id": package_id, "processed": 3, "saved": 2, "rejected": 1, "skipped": 0}

    monkeypatch.setattr(tasks, "logger", logger, raising=False)
    monkeypatch.setattr(tasks, "acquire_once", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(tasks, "bind_context", lambda **_kwargs: None)
    monkeypatch.setattr(tasks, "AsyncSessionLocal", lambda: DummySession())
    monkeypatch.setattr(tasks, "run_process_package", fake_run_process_package)

    result = tasks.process_package.run(17)

    assert result == {"package_id": 17, "processed": 3, "saved": 2, "rejected": 1, "skipped": 0}
    assert logger.records == [
        ("processor.task_started", {"package_id": 17}),
        (
            "processor.task_finished",
            {"package_id": 17, "processed": 3, "saved": 2, "rejected": 1, "skipped": 0},
        ),
    ]


def test_process_package_task_logs_rate_limit_and_reraises(monkeypatch: pytest.MonkeyPatch) -> None:
    logger = RecordingLogger()

    async def fake_run_process_package(session, package_id, *, raw_limit=None, top_limit=None, economy_mode=False):
        _ = (session, package_id, raw_limit, top_limit, economy_mode)
        raise RateLimitExceeded("quota denied")

    monkeypatch.setattr(tasks, "logger", logger, raising=False)
    monkeypatch.setattr(tasks, "acquire_once", lambda *_args, **_kwargs: True)
    monkeypatch.setattr(tasks, "bind_context", lambda **_kwargs: None)
    monkeypatch.setattr(tasks, "AsyncSessionLocal", lambda: DummySession())
    monkeypatch.setattr(tasks, "run_process_package", fake_run_process_package)

    with pytest.raises(RateLimitExceeded):
        tasks.process_package.run(23)

    assert logger.records == [
        ("processor.task_started", {"package_id": 23}),
        ("processor.task_rate_limited", {"package_id": 23}),
    ]


def test_process_package_task_uses_retry_aware_idempotency_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    logger = RecordingLogger()
    acquired_keys: list[str] = []
    seen_keys: set[str] = set()
    pipeline_calls: list[int] = []

    async def fake_run_process_package(session, package_id, *, raw_limit=None, top_limit=None, economy_mode=False):
        _ = (session, raw_limit, top_limit, economy_mode)
        pipeline_calls.append(package_id)
        return {"package_id": package_id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}

    def fake_acquire_once(key: str, ttl_seconds: int) -> bool:
        _ = ttl_seconds
        acquired_keys.append(key)
        if key in seen_keys:
            return False
        seen_keys.add(key)
        return True

    monkeypatch.setattr(tasks, "logger", logger, raising=False)
    monkeypatch.setattr(tasks, "acquire_once", fake_acquire_once)
    monkeypatch.setattr(tasks, "bind_context", lambda **_kwargs: None)
    monkeypatch.setattr(tasks, "AsyncSessionLocal", lambda: DummySession())
    monkeypatch.setattr(tasks, "run_process_package", fake_run_process_package)

    original_retries = tasks.process_package.request.retries
    try:
        tasks.process_package.request.retries = 0
        first = tasks.process_package.run(31)
        tasks.process_package.request.retries = 0
        duplicate = tasks.process_package.run(31)
        tasks.process_package.request.retries = 1
        retry_attempt = tasks.process_package.run(31)
    finally:
        tasks.process_package.request.retries = original_retries

    assert acquired_keys == [
        "process_package:31:attempt:0",
        "process_package:31:attempt:0",
        "process_package:31:attempt:1",
    ]
    assert pipeline_calls == [31, 31]
    assert first == {"package_id": 31, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert duplicate == {"package_id": 31, "processed": 0, "skipped": 1}
    assert retry_attempt == {"package_id": 31, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert logger.records == [
        ("processor.task_started", {"package_id": 31}),
        ("processor.task_finished", {"package_id": 31, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}),
        ("processor.task_started", {"package_id": 31}),
        ("processor.task_finished", {"package_id": 31, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}),
    ]


def test_process_package_task_is_configured_to_autoretry_rate_limit() -> None:
    task = tasks.process_package._get_current_object()

    assert RateLimitExceeded in task.autoretry_for
    assert task.retry_backoff is True
    assert task.retry_jitter is True
    assert task.retry_kwargs["max_retries"] == 6
