from __future__ import annotations

import time

import redis


TOKEN_BUCKET_LUA = """
local request_key = KEYS[1]
local token_key = KEYS[2]

local request_capacity = tonumber(ARGV[1])
local request_refill_per_ms = tonumber(ARGV[2])
local request_cost = tonumber(ARGV[3])
local token_capacity = tonumber(ARGV[4])
local token_refill_per_ms = tonumber(ARGV[5])
local token_cost = tonumber(ARGV[6])
local now_ms = tonumber(ARGV[7])

local request_bucket = redis.call('HMGET', request_key, 'tokens', 'updated_at')
local token_bucket = redis.call('HMGET', token_key, 'tokens', 'updated_at')

local request_tokens = tonumber(request_bucket[1]) or request_capacity
local request_updated_at = tonumber(request_bucket[2]) or now_ms
local token_tokens = tonumber(token_bucket[1]) or token_capacity
local token_updated_at = tonumber(token_bucket[2]) or now_ms

request_tokens = math.min(
  request_capacity,
  request_tokens + math.max(0, now_ms - request_updated_at) * request_refill_per_ms
)
token_tokens = math.min(
  token_capacity,
  token_tokens + math.max(0, now_ms - token_updated_at) * token_refill_per_ms
)

if request_tokens < request_cost or token_tokens < token_cost then
  redis.call('HMSET', request_key, 'tokens', request_tokens, 'updated_at', now_ms)
  redis.call('HMSET', token_key, 'tokens', token_tokens, 'updated_at', now_ms)
  redis.call('PEXPIRE', request_key, 120000)
  redis.call('PEXPIRE', token_key, 120000)
  return 0
end

request_tokens = request_tokens - request_cost
token_tokens = token_tokens - token_cost

redis.call('HMSET', request_key, 'tokens', request_tokens, 'updated_at', now_ms)
redis.call('HMSET', token_key, 'tokens', token_tokens, 'updated_at', now_ms)
redis.call('PEXPIRE', request_key, 120000)
redis.call('PEXPIRE', token_key, 120000)
return 1
"""


class RateLimitExceeded(Exception):
    pass


class RedisTokenBucketLimiter:
    def __init__(
        self,
        *,
        redis_url: str | None = None,
        redis_client=None,
        rpm: int,
        tpm: int,
        namespace: str = "liveinfo:claude",
        now_ms_fn=None,
    ) -> None:
        if rpm <= 0 or tpm <= 0:
            raise ValueError("rpm and tpm must be positive")
        self.client = redis_client or redis.Redis.from_url(redis_url or "redis://localhost:6379/0")
        self.rpm = rpm
        self.tpm = tpm
        self.namespace = namespace
        self.now_ms_fn = now_ms_fn or (lambda: int(time.time() * 1000))

    def acquire(self, *, request_tokens: int) -> None:
        token_cost = max(1, int(request_tokens))
        now_ms = int(self.now_ms_fn())
        allowed = self.client.eval(
            TOKEN_BUCKET_LUA,
            2,
            f"{self.namespace}:requests",
            f"{self.namespace}:tokens",
            self.rpm,
            self.rpm / 60_000,
            1,
            self.tpm,
            self.tpm / 60_000,
            token_cost,
            now_ms,
        )
        if int(allowed) != 1:
            raise RateLimitExceeded("Global AI quota exhausted")
