import asyncio

from src.core.celery_app import celery_app
from src.core.db import AsyncSessionLocal
from src.core.idempotency import acquire_once
from src.core.logging_utils import bind_context
from src.publishers.service import publish_approved_articles, publish_approved_articles_for_package


@celery_app.task(name="publishers.publish_approved", time_limit=600, soft_time_limit=540)
def publish_approved() -> dict[str, int]:
    bind_context(task_id=str(publish_approved.request.id) if publish_approved.request else None)
    if not acquire_once("publish_approved", ttl_seconds=300):
        return {"published": 0, "skipped": 1}

    async def _run() -> dict[str, int]:
        async with AsyncSessionLocal() as session:
            return await publish_approved_articles(session)

    return asyncio.run(_run())


@celery_app.task(name="publishers.publish_package_approved", time_limit=600, soft_time_limit=540)
def publish_package_approved(package_id: int) -> dict[str, int]:
    bind_context(package_id=package_id, task_id=str(publish_package_approved.request.id) if publish_package_approved.request else None)
    if not acquire_once(f"publish_package_approved:{package_id}", ttl_seconds=300):
        return {"published": 0, "skipped": 1}

    async def _run() -> dict[str, int]:
        async with AsyncSessionLocal() as session:
            return await publish_approved_articles_for_package(session, package_id)

    return asyncio.run(_run())
