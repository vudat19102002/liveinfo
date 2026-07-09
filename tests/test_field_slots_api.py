from __future__ import annotations

import asyncio
from datetime import time

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.core.models.package import Package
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


async def _create_field(session: AsyncSession) -> Package:
    field = Package(
        name="Field slot test",
        description="Field slot management",
        is_active=False,
        is_paused=False,
    )
    session.add(field)
    await session.commit()
    await session.refresh(field)
    return field


async def _create_slot(
    session: AsyncSession,
    *,
    field_id: int,
    slot_name: str = "Ban tin sang",
    deadline_time: time = time(8, 0),
    is_active: bool = True,
    delivery_target: str = "sms_xml_feed",
) -> ScheduleSlot:
    slot = ScheduleSlot(
        package_id=field_id,
        slot_name=slot_name,
        is_active=is_active,
        deadline_time=deadline_time,
        timezone="Asia/Ho_Chi_Minh",
        delivery_target=delivery_target,
        requires_manual_review=True,
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
        dedup_lookback_hours=24,
    )
    session.add(slot)
    await session.commit()
    await session.refresh(slot)
    return slot


@pytest.mark.asyncio
async def test_list_field_slots_returns_slots_sorted_by_deadline(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)
        await _create_slot(session, field_id=field.id, slot_name="Ban tin chieu", deadline_time=time(14, 0))
        await _create_slot(session, field_id=field.id, slot_name="Ban tin sang", deadline_time=time(8, 0))

    response = await client.get(f"/fields/{field.id}/slots")

    assert response.status_code == 200
    payload = response.json()
    assert [item["slot_name"] for item in payload["slots"]] == ["Ban tin sang", "Ban tin chieu"]


@pytest.mark.asyncio
async def test_create_field_slot_returns_slot_and_validation_feedback(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)

    response = await client.post(
        f"/fields/{field.id}/slots",
        json={
            "slot_name": "Ban tin sang",
            "is_active": True,
            "deadline_time": "08:00:00",
            "timezone": "Asia/Ho_Chi_Minh",
            "delivery_target": "sms_xml_feed",
            "requires_manual_review": True,
            "collection_window_hours": 24,
            "collection_cutoff_minutes_before_deadline": 60,
            "dedup_lookback_hours": 24,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Đã thêm mốc lịch"
    assert payload["slot"]["slot_name"] == "Ban tin sang"
    assert payload["validation"]["ready_for_activation"] is True
    assert payload["validation"]["blockers"] == []


@pytest.mark.asyncio
async def test_create_field_slot_rejects_blank_target_and_invalid_timezone(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)

    response = await client.post(
        f"/fields/{field.id}/slots",
        json={
            "slot_name": "Slot loi",
            "is_active": True,
            "deadline_time": "08:00:00",
            "timezone": "Bad/Timezone",
            "delivery_target": "   ",
            "requires_manual_review": True,
            "collection_window_hours": 24,
            "collection_cutoff_minutes_before_deadline": 60,
            "dedup_lookback_hours": 24,
        },
    )

    assert response.status_code == 400
    payload = response.json()
    assert payload["message"] == "Mốc lịch chưa hợp lệ"
    assert payload["blockers"]


@pytest.mark.asyncio
async def test_update_field_slot_persists_active_and_deadline(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)
        slot = await _create_slot(session, field_id=field.id)

    response = await client.patch(
        f"/fields/{field.id}/slots/{slot.id}",
        json={"is_active": False, "deadline_time": "09:30:00"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Đã cập nhật mốc lịch"
    assert payload["slot"]["is_active"] is False
    assert payload["slot"]["deadline_time"] == "09:30:00"


@pytest.mark.asyncio
async def test_delete_field_slot_removes_slot(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)
        slot = await _create_slot(session, field_id=field.id)

    response = await client.delete(f"/fields/{field.id}/slots/{slot.id}")

    assert response.status_code == 200
    assert response.json()["message"] == "Đã xóa mốc lịch"

    async with session_factory() as session:
        stored = await session.get(ScheduleSlot, slot.id)
        assert stored is None


@pytest.mark.asyncio
async def test_disabling_last_active_slot_breaks_field_readiness(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_field(session)
        slot = await _create_slot(session, field_id=field.id, is_active=True)

    response = await client.patch(
        f"/fields/{field.id}/slots/{slot.id}",
        json={"is_active": False},
    )
    assert response.status_code == 200

    setup_response = await client.get(f"/fields/{field.id}/setup")
    assert setup_response.status_code == 200
    assert setup_response.json()["readiness"]["ready_for_activation"] is False
