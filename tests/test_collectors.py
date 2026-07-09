from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.models.field_source import FieldSource
from src.core.models.package import Package
from src.core.models.package_source import PackageSource
from src.core.models.raw_article import RawArticle
from src.collectors import orchestrator
from src.collectors import tasks as collector_tasks
from src.collectors.utils import dedup_urls, filter_recent_24h


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db_session:
        yield db_session

    await engine.dispose()


def test_filter_recent_24h_keeps_only_fresh_items() -> None:
    now = datetime(2026, 4, 5, 12, 0, tzinfo=timezone.utc)
    items = [
        {"url": "https://example.com/fresh", "published_at": now - timedelta(hours=1)},
        {"url": "https://example.com/old", "published_at": now - timedelta(hours=25)},
        {"url": "https://example.com/missing"},
    ]

    kept = filter_recent_24h(items, now=now)

    assert [item["url"] for item in kept] == [
        "https://example.com/fresh",
        "https://example.com/missing",
    ]


def test_dedup_urls_keeps_first_item_per_url() -> None:
    items = [
        {"url": "https://example.com/a", "title": "first"},
        {"url": "https://example.com/a", "title": "duplicate"},
        {"url": "https://example.com/b", "title": "second"},
    ]

    deduped = dedup_urls(items)

    assert [item["title"] for item in deduped] == ["first", "second"]


@pytest.mark.asyncio
async def test_collect_for_package_persists_discovered_sources_and_raw_articles(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = Package(name="Giao thong", description="Tin giao thong")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    manual_source = PackageSource(
        package_id=package.id,
        source_type="rss",
        source_url="https://manual.example/rss",
        source_name="Manual RSS",
        discovered_by_ai=False,
        is_active=True,
    )
    session.add(manual_source)
    await session.commit()

    discovered = [
        {
            "source_type": "ai_discovered",
            "source_url": "https://ai.example/rss",
            "source_name": "AI RSS",
            "discovered_by_ai": True,
            "is_active": True,
        }
    ]

    async def fake_discovery(*_args, **_kwargs):
        return discovered

    async def fake_collect(_source):
        return [
            {
                "title": "Fresh article",
                "url": "https://news.example/article-1",
                "raw_content": "raw content",
                "published_at": datetime.now(timezone.utc),
                "source": "AI RSS",
                "source_type": "ai_discovered",
                "metadata": {"rank": 1},
            }
        ]

    monkeypatch.setattr(orchestrator, "run_discovery_flow", fake_discovery)
    monkeypatch.setattr(
        orchestrator,
        "adapter_map",
        {
            "rss": fake_collect,
            "ai_discovered": fake_collect,
        },
    )

    collected = await orchestrator.collect_for_package(session, package.id)

    assert collected == 1

    sources = (await session.execute(select(PackageSource))).scalars().all()
    assert len(sources) == 2
    assert any(source.discovered_by_ai and source.source_type == "ai_discovered" for source in sources)

    raw_articles = (await session.execute(select(RawArticle))).scalars().all()
    assert len(raw_articles) == 1
    assert raw_articles[0].package_ids == [package.id]


@pytest.mark.asyncio
async def test_collect_for_package_uses_field_sources_when_present(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = Package(name="Phong thuy", description="Tin phong thuy", keywords="phong thuy, tu vi")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    session.add(
        FieldSource(
            package_id=package.id,
            source_name="Field RSS",
            platform="web",
            source_kind="rss",
            collection_method="rss_then_crawl",
            entry_value="https://field.example/rss",
            enabled=True,
            trust_tier="A",
            is_experimental=False,
        )
    )
    await session.commit()

    seen_urls: list[str] = []

    async def fake_collect(source):
        seen_urls.append(source.source_url)
        return [
            {
                "title": "Field source article",
                "url": "https://field.example/article-1",
                "raw_content": "raw content",
                "published_at": datetime.now(timezone.utc),
                "source": "Field RSS",
                "source_type": "rss",
                "metadata": {},
            }
        ]

    async def fake_discovery(*_args, **_kwargs):
        return []

    monkeypatch.setattr(orchestrator, "run_discovery_flow", fake_discovery)
    monkeypatch.setattr(orchestrator, "adapter_map", {"rss": fake_collect})

    collected = await orchestrator.collect_for_package(session, package.id)

    assert collected == 1
    assert seen_urls == ["https://field.example/rss"]
    raw_articles = (await session.execute(select(RawArticle))).scalars().all()
    assert len(raw_articles) == 1
    assert raw_articles[0].title == "Field source article"


@pytest.mark.asyncio
async def test_collect_for_package_prefers_field_sources_over_package_sources(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = Package(name="Phong thuy", description="Tin phong thuy", keywords="phong thuy")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    session.add_all(
        [
            PackageSource(
                package_id=package.id,
                source_type="rss",
                source_url="https://legacy.example/rss",
                source_name="Legacy RSS",
                discovered_by_ai=False,
                is_active=True,
            ),
            FieldSource(
                package_id=package.id,
                source_name="Field RSS",
                platform="web",
                source_kind="rss",
                collection_method="rss_then_crawl",
                entry_value="https://field.example/rss",
                enabled=True,
                trust_tier="A",
                is_experimental=False,
            ),
        ]
    )
    await session.commit()

    seen_urls: list[str] = []

    async def fake_collect(source):
        seen_urls.append(source.source_url)
        return [
            {
                "title": "Chosen source article",
                "url": f"{source.source_url}/article-1",
                "raw_content": "raw content",
                "published_at": datetime.now(timezone.utc),
                "source": getattr(source, "source_name", source.source_url),
                "source_type": "rss",
                "metadata": {},
            }
        ]

    async def fake_discovery(*_args, **_kwargs):
        return []

    monkeypatch.setattr(orchestrator, "run_discovery_flow", fake_discovery)
    monkeypatch.setattr(orchestrator, "adapter_map", {"rss": fake_collect})

    collected = await orchestrator.collect_for_package(session, package.id)

    assert collected == 1
    assert seen_urls == ["https://field.example/rss"]


@pytest.mark.asyncio
async def test_collect_for_package_falls_back_to_package_sources_when_field_sources_unsupported(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = Package(name="Phong thuy", description="Tin phong thuy", keywords="phong thuy")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    session.add_all(
        [
            PackageSource(
                package_id=package.id,
                source_type="rss",
                source_url="https://legacy.example/rss",
                source_name="Legacy RSS",
                discovered_by_ai=False,
                is_active=True,
            ),
            FieldSource(
                package_id=package.id,
                source_name="Unsupported X",
                platform="x",
                source_kind="x_account",
                collection_method="official_api_poll",
                entry_value="@phongthuy",
                enabled=True,
                trust_tier="B",
                is_experimental=False,
            ),
        ]
    )
    await session.commit()

    seen_urls: list[str] = []

    async def fake_collect(source):
        seen_urls.append(source.source_url)
        return [
            {
                "title": "Legacy fallback article",
                "url": "https://legacy.example/article-1",
                "raw_content": "raw content",
                "published_at": datetime.now(timezone.utc),
                "source": "Legacy RSS",
                "source_type": "rss",
                "metadata": {},
            }
        ]

    async def fake_discovery(*_args, **_kwargs):
        return []

    monkeypatch.setattr(orchestrator, "run_discovery_flow", fake_discovery)
    monkeypatch.setattr(orchestrator, "adapter_map", {"rss": fake_collect})

    collected = await orchestrator.collect_for_package(session, package.id)

    assert collected == 1
    assert seen_urls == ["https://legacy.example/rss"]


@pytest.mark.asyncio
async def test_collect_all_active_packages_skips_paused_fields(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active_package = Package(name="Active field", description="Collect me", is_active=True, is_paused=False)
    paused_package = Package(name="Paused field", description="Skip me", is_active=True, is_paused=True)
    inactive_package = Package(name="Inactive field", description="Skip me too", is_active=False, is_paused=False)
    session.add_all([active_package, paused_package, inactive_package])
    await session.commit()
    await session.refresh(active_package)
    await session.refresh(paused_package)
    await session.refresh(inactive_package)

    seen_package_ids: list[int] = []

    class _SessionContext:
        async def __aenter__(self) -> AsyncSession:
            return session

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

    async def fake_collect_package_async(package_id: int) -> dict[str, int]:
        seen_package_ids.append(package_id)
        return {"package_id": package_id, "collected": 1}

    monkeypatch.setattr(collector_tasks, "AsyncSessionLocal", lambda: _SessionContext())
    monkeypatch.setattr(collector_tasks, "_collect_package_async", fake_collect_package_async)

    result = await collector_tasks._collect_all_active_packages_async()

    assert seen_package_ids == [active_package.id]
    assert result == {"packages": 1, "collected": 1}


@pytest.mark.asyncio
async def test_collect_all_active_packages_reports_packages_with_new_raw(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_package = Package(name="First", description="Collect me", is_active=True, is_paused=False)
    second_package = Package(name="Second", description="Collect me too", is_active=True, is_paused=False)
    session.add_all([first_package, second_package])
    await session.commit()
    await session.refresh(first_package)
    await session.refresh(second_package)

    class _SessionContext:
        async def __aenter__(self) -> AsyncSession:
            return session

        async def __aexit__(self, exc_type, exc, tb) -> bool:
            return False

    async def fake_collect_package_async(package_id: int) -> dict[str, int]:
        if package_id == first_package.id:
            return {"package_id": package_id, "collected": 2}
        return {"package_id": package_id, "collected": 0}

    monkeypatch.setattr(collector_tasks, "AsyncSessionLocal", lambda: _SessionContext())
    monkeypatch.setattr(collector_tasks, "_collect_package_async", fake_collect_package_async)

    result = await collector_tasks._collect_all_active_packages_internal_async()

    assert result == {
        "packages_checked": 2,
        "collected": 2,
        "package_ids_with_new_raw": [first_package.id],
    }
