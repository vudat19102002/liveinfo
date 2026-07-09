from __future__ import annotations

import asyncio
from random import uniform

import structlog

from src.core.celery_app import celery_app
from src.core.config import settings
from src.core.db import AsyncSessionLocal
from src.core.idempotency import acquire_once
from src.core.logging_utils import bind_context
from src.processors.pipeline import process_package as run_process_package

logger = structlog.get_logger(__name__)


async def _process_package_async(package_id: int) -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        return await run_process_package(session, package_id)


async def _collect_all_active_packages_internal_async() -> dict[str, object]:
    from src.collectors.tasks import _collect_all_active_packages_internal_async as collect_internal

    return await collect_internal()


async def _collect_and_process_active_packages_async() -> dict[str, int]:
    collect_result = await _collect_all_active_packages_internal_async()
    package_ids = list(collect_result["package_ids_with_new_raw"])
    packages_checked = int(collect_result["packages_checked"])
    collected = int(collect_result["collected"])
    last_countdown = 0.0

    logger.info(
        "automation.dispatch_started",
        packages_checked=packages_checked,
        packages_with_new_raw=len(package_ids),
        collected=collected,
    )

    for index, package_id in enumerate(package_ids):
        calculated = index * settings.automation_stagger_base_seconds + _stagger_jitter_seconds()
        countdown = round(max(last_countdown, calculated), 2)
        last_countdown = countdown
        logger.info(
            "automation.dispatch_package",
            package_id=int(package_id),
            countdown=countdown,
            dispatch_index=index,
        )
        _dispatch_process_package_task(package_id=int(package_id), countdown=countdown)

    result = {
        "packages_checked": packages_checked,
        "packages_with_new_raw": len(package_ids),
        "collected": collected,
        "dispatched_packages": len(package_ids),
    }
    logger.info("automation.dispatch_completed", **result)
    return result


def _stagger_jitter_seconds() -> float:
    return uniform(0.1, 1.5)


def _dispatch_process_package_task(*, package_id: int, countdown: float) -> None:
    from src.processors.tasks import process_package

    process_package.apply_async(kwargs={"package_id": package_id}, countdown=countdown)


@celery_app.task(name="automation.collect_and_process_active_packages", time_limit=7200, soft_time_limit=7000)
def collect_and_process_active_packages() -> dict[str, int]:
    bind_context(
        task_id=str(collect_and_process_active_packages.request.id)
        if collect_and_process_active_packages.request
        else None
    )
    if not acquire_once("collect_and_process_active_packages", ttl_seconds=300):
        return {"processed": 0, "skipped": 1}
    return asyncio.run(_collect_and_process_active_packages_async())
