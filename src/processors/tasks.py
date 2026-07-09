import asyncio

import structlog

from src.core.celery_app import celery_app
from src.core.db import AsyncSessionLocal
from src.core.idempotency import acquire_once
from src.core.logging_utils import bind_context
from src.core.rate_limit import RateLimitExceeded
from src.processors.pipeline import process_all_ready_packages as run_process_all_ready_packages
from src.processors.pipeline import process_package as run_process_package

logger = structlog.get_logger(__name__)


def _process_package_idempotency_key(package_id: int) -> str:
    retry_attempt = getattr(process_package.request, "retries", 0) if process_package.request else 0
    return f"process_package:{package_id}:attempt:{retry_attempt}"


@celery_app.task(
    name="processors.process_package",
    autoretry_for=(RateLimitExceeded,),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={"max_retries": 6},
    time_limit=1800,
    soft_time_limit=1500,
)
def process_package(
    package_id: int,
    *,
    raw_limit: int | None = None,
    top_limit: int | None = None,
    economy_mode: bool = False,
) -> dict[str, int]:
    bind_context(package_id=package_id, task_id=str(process_package.request.id) if process_package.request else None)
    if not acquire_once(_process_package_idempotency_key(package_id), ttl_seconds=300):
        return {"package_id": package_id, "processed": 0, "skipped": 1}
    logger.info("processor.task_started", package_id=package_id)

    async def _run() -> dict[str, int]:
        async with AsyncSessionLocal() as session:
            return await run_process_package(
                session,
                package_id,
                raw_limit=raw_limit,
                top_limit=top_limit,
                economy_mode=economy_mode,
            )

    try:
        result = asyncio.run(_run())
    except RateLimitExceeded:
        logger.info("processor.task_rate_limited", package_id=package_id)
        raise
    result_summary = {key: value for key, value in result.items() if key != "package_id"}
    logger.info("processor.task_finished", package_id=package_id, **result_summary)
    return result


@celery_app.task(name="processors.process_all_ready_packages", time_limit=3600, soft_time_limit=3300)
def process_all_ready_packages() -> dict[str, int]:
    bind_context(task_id=str(process_all_ready_packages.request.id) if process_all_ready_packages.request else None)
    if not acquire_once("process_all_ready_packages", ttl_seconds=300):
        return {"processed": 0, "skipped": 1}

    async def _run() -> dict[str, int]:
        async with AsyncSessionLocal() as session:
            return await run_process_all_ready_packages(session)

    return asyncio.run(_run())
