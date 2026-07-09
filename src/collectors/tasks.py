from __future__ import annotations

import asyncio

from sqlalchemy import select

from src.collectors.orchestrator import collect_for_package
from src.core.celery_app import celery_app
from src.core.db import AsyncSessionLocal
from src.core.idempotency import acquire_once
from src.core.logging_utils import bind_context
from src.core.models.package import Package


async def _collect_package_async(package_id: int) -> dict[str, int]:
    async with AsyncSessionLocal() as session:
        collected = await collect_for_package(session, package_id)
    return {"package_id": package_id, "collected": collected}


@celery_app.task(name="collectors.collect_package", time_limit=300, soft_time_limit=270)
def collect_package(package_id: int) -> dict[str, int]:
    bind_context(package_id=package_id, task_id=str(collect_package.request.id) if collect_package.request else None)
    if not acquire_once(f"collect_package:{package_id}", ttl_seconds=300):
        return {"package_id": package_id, "collected": 0, "skipped": 1}
    return asyncio.run(_collect_package_async(package_id))


async def _collect_all_active_packages_async() -> dict[str, int]:
    result = await _collect_all_active_packages_internal_async()
    return {"packages": int(result["packages_checked"]), "collected": int(result["collected"])}


async def _collect_all_active_packages_internal_async() -> dict[str, object]:
    async with AsyncSessionLocal() as session:
        result = await session.scalars(
            select(Package.id).where(
                Package.is_active.is_(True),
                Package.is_paused.is_(False),
            )
        )
        package_ids = list(result.all())
    total = 0
    package_ids_with_new_raw: list[int] = []
    for package_id in package_ids:
        collect_result = await _collect_package_async(package_id)
        collected = int(collect_result["collected"])
        total += collected
        if collected > 0:
            package_ids_with_new_raw.append(package_id)
    return {
        "packages_checked": len(package_ids),
        "collected": total,
        "package_ids_with_new_raw": package_ids_with_new_raw,
    }


@celery_app.task(name="collectors.collect_all_active_packages", time_limit=3600, soft_time_limit=3300)
def collect_all_active_packages() -> dict[str, int]:
    bind_context(task_id=str(collect_all_active_packages.request.id) if collect_all_active_packages.request else None)
    if not acquire_once("collect_all_active_packages", ttl_seconds=300):
        return {"collected": 0, "skipped": 1}
    return asyncio.run(_collect_all_active_packages_async())
