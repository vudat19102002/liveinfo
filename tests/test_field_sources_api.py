from __future__ import annotations

import asyncio

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.core.models.field_source import FieldSource
from src.core.models.package import Package
from src.main import app as fastapi_app


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path/'test.db'}"
    engine = create_async_engine(db_url, echo=False, future=True)
    async_session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_session
    await engine.dispose()


@pytest.fixture()
async def client(session_factory):
    async def _override_db():
        async with session_factory() as db_session:
            yield db_session

    app: FastAPI = fastapi_app
    app.dependency_overrides[get_db_session] = _override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _create_field(session: AsyncSession) -> Package:
    field = Package(
        name="Field source test",
        description="Field source management",
        is_active=False,
        is_paused=False,
    )
    session.add(field)
    await session.commit()
    await session.refresh(field)
    return field


async def _create_source(
    session: AsyncSession,
    *,
    field_id: int,
    source_name: str = "RSS A",
    priority: int = 10,
    enabled: bool = True,
    trust_tier: str = "A",
    is_experimental: bool = False,
) -> FieldSource:
    source = FieldSource(
        package_id=field_id,
        source_name=source_name,
        platform="web",
        source_kind="rss",
        collection_method="rss_then_crawl",
        entry_value=f"https://example.com/{source_name.lower().replace(' ', '-')}.xml",
        priority=priority,
        enabled=enabled,
        trust_tier=trust_tier,
        is_experimental=is_experimental,
    )
    session.add(source)
    await session.commit()
    await session.refresh(source)
    return source


@pytest.mark.asyncio
async def test_list_field_sources_returns_sources_for_field(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)
        await _create_source(session, field_id=field.id, source_name="RSS B", priority=20)
        await _create_source(session, field_id=field.id, source_name="RSS A", priority=10)

    response = await client.get(f"/fields/{field.id}/sources")

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["sources"]) == 2
    assert [item["source_name"] for item in payload["sources"]] == ["RSS A", "RSS B"]


@pytest.mark.asyncio
async def test_create_field_source_returns_source_and_validation_feedback(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)

    response = await client.post(
        f"/fields/{field.id}/sources",
        json={
            "source_name": "RSS A",
            "platform": "web",
            "source_kind": "rss",
            "collection_method": "rss_then_crawl",
            "entry_value": "https://example.com/feed.xml",
            "priority": 10,
            "enabled": True,
            "trust_tier": "A",
            "is_experimental": False,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Đã thêm nguồn"
    assert payload["source"]["source_name"] == "RSS A"
    assert payload["validation"]["ready_for_activation"] is True
    assert payload["validation"]["blockers"] == []


@pytest.mark.asyncio
async def test_create_field_source_rejects_missing_kind_and_collection_method(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)

    response = await client.post(
        f"/fields/{field.id}/sources",
        json={
            "source_name": "Nguon loi",
            "platform": "web",
            "source_kind": "",
            "collection_method": "",
            "entry_value": "https://example.com/feed.xml",
        },
    )

    assert response.status_code == 400
    payload = response.json()
    assert payload["message"] == "Nguồn chưa hợp lệ"
    assert payload["blockers"]


@pytest.mark.asyncio
async def test_update_field_source_persists_enabled_and_priority(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)
        source = await _create_source(session, field_id=field.id)

    response = await client.patch(
        f"/fields/{field.id}/sources/{source.id}",
        json={"enabled": False, "priority": 5},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Đã cập nhật nguồn"
    assert payload["source"]["enabled"] is False
    assert payload["source"]["priority"] == 5


@pytest.mark.asyncio
async def test_delete_field_source_removes_source(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)
        source = await _create_source(session, field_id=field.id)

    response = await client.delete(f"/fields/{field.id}/sources/{source.id}")

    assert response.status_code == 200
    assert response.json()["message"] == "Đã xóa nguồn"

    async with session_factory() as session:
        stored = await session.get(FieldSource, source.id)
        assert stored is None


@pytest.mark.asyncio
async def test_create_experimental_field_source_returns_warning_feedback(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)

    response = await client.post(
        f"/fields/{field.id}/sources",
        json={
            "source_name": "Twitter bridge",
            "platform": "other_api",
            "source_kind": "api_provider",
            "collection_method": "third_party_api_poll",
            "entry_value": "https://example.com/api",
            "priority": 10,
            "enabled": True,
            "trust_tier": "C",
            "is_experimental": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["validation"]["warnings"]


@pytest.mark.asyncio
async def test_disabling_last_enabled_source_breaks_field_readiness(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)
        source = await _create_source(session, field_id=field.id, enabled=True)

    disable_response = await client.patch(
        f"/fields/{field.id}/sources/{source.id}",
        json={"enabled": False},
    )

    assert disable_response.status_code == 200

    setup_response = await client.get(f"/fields/{field.id}/setup")
    assert setup_response.status_code == 200
    assert setup_response.json()["readiness"]["ready_for_activation"] is False
