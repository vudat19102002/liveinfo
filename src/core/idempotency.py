from __future__ import annotations

import time
from typing import Protocol

import redis

from src.core.config import settings


class SupportsSetNX(Protocol):
    def set(self, name: str, value: str, ex: int | None = None, nx: bool = False) -> bool | bytes | None: ...


def get_redis_client() -> SupportsSetNX:
    return redis.Redis.from_url(settings.celery_broker_url)


def acquire_once(key: str, ttl_seconds: int = 300, client: SupportsSetNX | None = None) -> bool:
    """
    Acquire an idempotency token.
    Returns True if acquired (not seen recently), False if duplicate.
    """

    redis_client = client or get_redis_client()
    try:
        result = redis_client.set(key, str(time.time()), ex=ttl_seconds, nx=True)
    except Exception:
        # In case Redis is unreachable, fall back to allowing execution to avoid hard fail
        return True
    return bool(result)
