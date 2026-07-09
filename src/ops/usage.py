from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import get_settings
from src.core.models.ai_usage_event import AIUsageEvent

UsageRecorder = Callable[..., Awaitable[None]]


@lru_cache(maxsize=1)
def _load_cost_rates() -> dict[str, Any]:
    raw = get_settings().ai_cost_rates_json.strip() or "{}"
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def estimate_ai_usage_cost(
    *,
    provider: str,
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> float | None:
    rates = _load_cost_rates()
    provider_rates = rates.get(provider, {})
    if not isinstance(provider_rates, dict):
        return None

    model_rates = provider_rates.get(model) or provider_rates.get("*")
    if not isinstance(model_rates, dict):
        return None

    input_rate = model_rates.get("input_per_million")
    output_rate = model_rates.get("output_per_million")
    if not isinstance(input_rate, (int, float)) or not isinstance(output_rate, (int, float)):
        return None

    in_tokens = max(int(input_tokens or 0), 0)
    out_tokens = max(int(output_tokens or 0), 0)
    cost = (in_tokens / 1_000_000.0) * float(input_rate) + (out_tokens / 1_000_000.0) * float(output_rate)
    return round(cost, 8)


async def record_ai_usage_event(
    session: AsyncSession,
    *,
    package_id: int,
    stage: str,
    provider: str,
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> None:
    session.add(
        AIUsageEvent(
            package_id=package_id,
            stage=stage,
            provider=provider,
            model=model,
            input_tokens=max(int(input_tokens or 0), 0),
            output_tokens=max(int(output_tokens or 0), 0),
            estimated_cost_usd=estimate_ai_usage_cost(
                provider=provider,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            ),
        )
    )


def make_ai_usage_recorder(session: AsyncSession, package_id: int) -> UsageRecorder:
    async def _recorder(
        *,
        stage: str,
        provider: str,
        model: str,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> None:
        await record_ai_usage_event(
            session,
            package_id=package_id,
            stage=stage,
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    return _recorder
