from __future__ import annotations

import pytest

from src.core.rate_limit import RateLimitExceeded, RedisTokenBucketLimiter


class FakeRedis:
    def __init__(self) -> None:
        self.request_tokens: float | None = None
        self.request_updated_at = 0
        self.token_tokens: float | None = None
        self.token_updated_at = 0

    def eval(self, _script: str, _numkeys: int, *_args):
        (
            _request_key,
            _token_key,
            request_capacity,
            request_refill_per_ms,
            request_cost,
            token_capacity,
            token_refill_per_ms,
            token_cost,
            now_ms,
        ) = _args

        request_tokens = float(request_capacity) if self.request_tokens is None else self.request_tokens
        token_tokens = float(token_capacity) if self.token_tokens is None else self.token_tokens

        self.request_tokens = min(
            float(request_capacity),
            request_tokens + max(0, now_ms - self.request_updated_at) * float(request_refill_per_ms),
        )
        self.token_tokens = min(
            float(token_capacity),
            token_tokens + max(0, now_ms - self.token_updated_at) * float(token_refill_per_ms),
        )
        self.request_updated_at = now_ms
        self.token_updated_at = now_ms

        if self.request_tokens < float(request_cost) or self.token_tokens < float(token_cost):
            return 0

        self.request_tokens -= float(request_cost)
        self.token_tokens -= float(token_cost)
        return 1


def test_rate_limit_denies_when_request_bucket_is_empty() -> None:
    current_ms = 0
    limiter = RedisTokenBucketLimiter(
        redis_client=FakeRedis(),
        rpm=1,
        tpm=100,
        namespace="test",
        now_ms_fn=lambda: current_ms,
    )

    limiter.acquire(request_tokens=50)

    with pytest.raises(RateLimitExceeded):
        limiter.acquire(request_tokens=10)


def test_rate_limit_denies_when_token_bucket_is_empty() -> None:
    limiter = RedisTokenBucketLimiter(
        redis_client=FakeRedis(),
        rpm=10,
        tpm=100,
        namespace="test",
        now_ms_fn=lambda: 0,
    )

    with pytest.raises(RateLimitExceeded):
        limiter.acquire(request_tokens=101)


def test_rate_limit_refills_after_time_passes() -> None:
    current_ms = 0
    limiter = RedisTokenBucketLimiter(
        redis_client=FakeRedis(),
        rpm=1,
        tpm=100,
        namespace="test",
        now_ms_fn=lambda: current_ms,
    )

    limiter.acquire(request_tokens=50)
    current_ms = 60_000

    limiter.acquire(request_tokens=50)
