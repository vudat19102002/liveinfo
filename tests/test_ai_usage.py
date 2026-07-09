from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.models.ai_usage_event import AIUsageEvent
from src.core.models.package import Package
from src.ops.usage import estimate_ai_usage_cost, make_ai_usage_recorder


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db_session:
        yield db_session

    await engine.dispose()


@pytest.mark.asyncio
async def test_usage_recorder_persists_ai_usage_event(session: AsyncSession) -> None:
    package = Package(name="Field A", description="Mo ta A")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    recorder = make_ai_usage_recorder(session, package.id)
    await recorder(
        stage="content_filter",
        provider="claude",
        model="claude-3-5-haiku-latest",
        input_tokens=123,
        output_tokens=45,
    )
    await session.commit()

    event = (await session.scalars(select(AIUsageEvent))).one()
    assert event.package_id == package.id
    assert event.stage == "content_filter"
    assert event.provider == "claude"
    assert event.model == "claude-3-5-haiku-latest"
    assert event.input_tokens == 123
    assert event.output_tokens == 45


@pytest.mark.asyncio
async def test_estimate_ai_usage_cost_returns_none_without_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_COST_RATES_JSON", "{}")
    from src.core.config import get_settings

    get_settings.cache_clear()
    from src.ops import usage as usage_module

    usage_module._load_cost_rates.cache_clear()

    assert estimate_ai_usage_cost(
        provider="claude",
        model="claude-3-5-haiku-latest",
        input_tokens=1_000,
        output_tokens=500,
    ) is None


@pytest.mark.asyncio
async def test_estimate_ai_usage_cost_uses_configured_model_rates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "AI_COST_RATES_JSON",
        '{"claude":{"claude-haiku-4-5-20251001":{"input_per_million":0.8,"output_per_million":4.0}}}',
    )
    from src.core.config import get_settings

    get_settings.cache_clear()
    from src.ops import usage as usage_module

    usage_module._load_cost_rates.cache_clear()

    cost = estimate_ai_usage_cost(
        provider="claude",
        model="claude-haiku-4-5-20251001",
        input_tokens=1_000,
        output_tokens=500,
    )

    assert cost == pytest.approx(0.0028)
