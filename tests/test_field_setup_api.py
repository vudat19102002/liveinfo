from __future__ import annotations

import asyncio
from datetime import time

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.core.models.content_filter import ContentFilter
from src.core.models.editorial_rule import EditorialRule
from src.core.models.field_source import FieldSource
from src.core.models.package import Package
from src.core.models.priority_rule import PriorityRule
from src.core.models.schedule_slot import ScheduleSlot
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


async def _seed_field(
    session: AsyncSession,
    *,
    ready: bool,
) -> Package:
    package = Package(
        name="Phong thuy",
        description="Noi dung phong thuy",
        is_active=False,
        is_paused=False,
    )
    session.add(package)
    await session.commit()
    await session.refresh(package)

    session.add(
        FieldSource(
            package_id=package.id,
            source_name="RSS A",
            platform="web",
            source_kind="rss",
            collection_method="rss_then_crawl",
            entry_value="https://example.com/feed.xml",
            priority=10,
            enabled=ready,
            trust_tier="A",
            is_experimental=False,
        )
    )

    if ready:
        session.add_all(
            [
                ContentFilter(
                    package_id=package.id,
                    rule_name="loc_dung_chu_de",
                    severity="hard_block",
                    instruction_text="Chi giu noi dung dung linh vuc.",
                    examples_positive="bai dung",
                    examples_negative="bai sai",
                    is_active=True,
                    sort_order=1,
                ),
                PriorityRule(
                    package_id=package.id,
                    rule_name="uu_tien",
                    instruction_text="Uu tien bai dung linh vuc.",
                    weight=10,
                    is_active=True,
                    sort_order=1,
                ),
                EditorialRule(
                    package_id=package.id,
                    rule_name="bien_tap",
                    instruction_text="Bien tap ngan gon, ro rang.",
                    style_type="news",
                    is_active=True,
                    sort_order=1,
                ),
                ScheduleSlot(
                    package_id=package.id,
                    slot_name="ban_tin_sang",
                    is_active=True,
                    deadline_time=time(8, 0),
                    timezone="Asia/Ho_Chi_Minh",
                    delivery_target="sms_xml_feed",
                    requires_manual_review=True,
                    collection_window_hours=24,
                    collection_cutoff_minutes_before_deadline=60,
                    dedup_lookback_hours=24,
                ),
            ]
        )

    await session.commit()
    return package


@pytest.mark.asyncio
async def test_get_field_setup_returns_sources_policies_slots_and_readiness(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        package = await _seed_field(session, ready=True)
        field_id = package.id

    response = await client.get(f"/fields/{field_id}/setup")

    assert response.status_code == 200
    payload = response.json()
    assert "field" in payload
    assert "sources" in payload
    assert "schedule_slots" in payload
    assert "readiness" in payload
    assert payload["field"]["id"] == field_id
    assert len(payload["sources"]) == 1
    assert len(payload["schedule_slots"]) == 1
    assert payload["readiness"]["ready_for_activation"] is True


@pytest.mark.asyncio
async def test_activate_field_returns_blockers_when_not_ready(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        package = await _seed_field(session, ready=False)
        field_id = package.id

    response = await client.post(f"/fields/{field_id}/activate")

    assert response.status_code == 400
    payload = response.json()
    assert payload["message"] == "Field chưa thể kích hoạt"
    assert payload["ready_for_activation"] is False
    assert payload["blockers"]


@pytest.mark.asyncio
async def test_pause_field_marks_field_paused(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        package = await _seed_field(session, ready=True)
        package.is_active = True
        await session.commit()
        field_id = package.id

    response = await client.post(f"/fields/{field_id}/pause")

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Field đã được tạm dừng"
    assert payload["field"]["is_paused"] is True
    assert payload["field"]["status"] == "paused"

    async with session_factory() as session:
        stored = await session.get(Package, field_id)
        assert stored is not None
        assert stored.is_paused is True


@pytest.mark.asyncio
async def test_activate_field_marks_field_active_when_ready(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        package = await _seed_field(session, ready=True)
        field_id = package.id

    response = await client.post(f"/fields/{field_id}/activate")

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Field đã được kích hoạt thành công"
    assert payload["ready_for_activation"] is True
    assert payload["field"]["is_active"] is True
    assert payload["field"]["is_paused"] is False
    assert payload["field"]["status"] == "active"

    async with session_factory() as session:
        stored = await session.get(Package, field_id)
        assert stored is not None
        assert stored.is_active is True
        assert stored.is_paused is False
