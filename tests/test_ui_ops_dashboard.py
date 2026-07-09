from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.main import app as fastapi_app
from tests.test_ops_api import _seed_ai_usage_data, _seed_dashboard_data


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'ui.db'}", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    yield session_factory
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


@pytest.mark.asyncio
async def test_ui_root_redirects_to_ops_dashboard(client: AsyncClient) -> None:
    response = await client.get("/ui/", follow_redirects=False)
    assert response.status_code in {302, 307}
    assert response.headers["location"] == "/ui/ops"


@pytest.mark.asyncio
async def test_ui_ops_page_contains_navigation_and_dashboard_shell(client: AsyncClient) -> None:
    response = await client.get("/ui/ops")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text

    assert '<html lang="vi">' in body
    assert "<title>Tổng quan Hệ thống</title>" in body
    assert "Bảng điều khiển Ops" in body
    assert "Duyệt bài" in body
    assert "Quản lý Lĩnh vực" in body
    assert "Xuất bản" in body
    assert "Lỗi kỹ thuật" in body
    assert 'href="/ui/technical"' in body
    assert "+ Tạo Lĩnh vực mới" in body
    assert 'href="/ui/fields/new"' in body
    assert 'href="/ui/fields"' in body
    assert "Quản lý Lĩnh vực" in body
    assert 'id="ops-health-block"' in body
    assert 'id="ops-top-metrics-block"' in body
    assert 'id="ops-queue-overview-block"' in body
    assert 'id="ops-cost-summary-block"' in body


@pytest.mark.asyncio
async def test_ui_technical_page_contains_failure_and_source_quality_sections(client: AsyncClient) -> None:
    response = await client.get("/ui/technical")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text

    assert "Lỗi kỹ thuật" in body
    assert "Nguyên nhân kỹ thuật theo mã lỗi" in body
    assert "Chất lượng nguồn theo ngày" in body
    assert 'href="/ui/technical"' in body


@pytest.mark.asyncio
async def test_ui_ops_partial_routes_render_real_ops_data(client: AsyncClient, session_factory) -> None:
    await _seed_dashboard_data(session_factory)
    await _seed_ai_usage_data(session_factory)

    health = await client.get("/ui/partials/ops/health")
    metrics = await client.get("/ui/partials/ops/top-metrics")
    queue = await client.get("/ui/partials/ops/queue-overview")
    cost = await client.get("/ui/partials/ops/cost-summary")

    for response in [health, metrics, queue, cost]:
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]

    assert "Cơ sở dữ liệu" in health.text
    assert "OK" in health.text

    assert "Tổng số Field" in metrics.text
    assert ">3<" in metrics.text
    assert "Chờ duyệt (Pending Review)" in metrics.text
    assert ">1<" in metrics.text

    assert "Linh vuc A" in queue.text
    assert "Linh vuc B" in queue.text
    assert "Đã xuất bản (Published)" in queue.text

    assert "Chi phí ước tính" in cost.text
    assert "$0.0122" in cost.text
    assert "620" in cost.text
