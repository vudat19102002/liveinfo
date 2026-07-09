from __future__ import annotations

import asyncio
from datetime import datetime, time, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.core.models.content_filter import ContentFilter
from src.core.models.field_source import FieldSource
from src.core.models.package import Package
from src.core.models.priority_rule import PriorityRule
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.core.models.schedule_slot import ScheduleSlot
from src.main import app as fastapi_app


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'ui_field_directory.db'}", echo=False, future=True)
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


async def _seed_field_directory(session_factory) -> tuple[int, int]:
    async with session_factory() as session:
        active_field = Package(
            name="Chiến sự thế giới",
            description="Noi dung ve xung dot va dia chinh tri",
            is_active=True,
            is_paused=False,
        )
        inactive_field = Package(
            name="Khoa học",
            description="Noi dung khoa hoc va cong nghe",
            is_active=False,
            is_paused=False,
        )
        session.add_all([active_field, inactive_field])
        await session.commit()
        await session.refresh(active_field)
        await session.refresh(inactive_field)

        session.add(
            FieldSource(
                package_id=active_field.id,
                source_name="Bao Thanh Nien",
                platform="web",
                source_kind="rss",
                collection_method="rss_then_crawl",
                entry_value="https://example.com/rss.xml",
                priority=100,
                enabled=True,
                trust_tier="B",
                is_experimental=False,
            )
        )
        session.add(
            ScheduleSlot(
                package_id=active_field.id,
                slot_name="Sang",
                is_active=True,
                deadline_time=time(8, 0),
                timezone="Asia/Ho_Chi_Minh",
                delivery_target="sms_xml_feed",
                requires_manual_review=True,
                collection_window_hours=24,
                collection_cutoff_minutes_before_deadline=60,
                dedup_lookback_hours=24,
            )
        )
        session.add(
            ContentFilter(
                package_id=active_field.id,
                rule_name="chan_tin_rac",
                severity="hard_block",
                instruction_text="Cam tin rac",
                is_active=True,
                sort_order=1,
            )
        )
        session.add(
            PriorityRule(
                package_id=active_field.id,
                rule_name="uu_tien_noi_bat",
                instruction_text="Uu tien noi dung quan trong",
                is_active=True,
                sort_order=1,
            )
        )
        await session.commit()

        raw = RawArticle(
            title="Tin chien su moi",
            url="https://example.com/chien-su-moi",
            raw_content="Noi dung thu thap",
            published_at=datetime(2026, 4, 13, 7, 0, tzinfo=timezone.utc),
            source="example",
            source_type="rss",
            package_ids=[active_field.id],
            metadata_json={},
        )
        session.add(raw)
        await session.commit()
        await session.refresh(raw)
        session.add_all(
            [
                ProcessedArticle(
                    raw_article_id=raw.id,
                    package_id=active_field.id,
                    summary="Tom tat pending",
                    edited_content="Noi dung pending",
                    status="pending_review",
                    standards_checked=True,
                    standards_passed=True,
                ),
                ProcessedArticle(
                    raw_article_id=raw.id,
                    package_id=active_field.id,
                    summary="Tom tat approved",
                    edited_content="Noi dung approved",
                    status="approved",
                    approved_at=datetime(2026, 4, 13, 8, 0, tzinfo=timezone.utc),
                    standards_checked=True,
                    standards_passed=True,
                ),
                ProcessedArticle(
                    raw_article_id=raw.id,
                    package_id=active_field.id,
                    summary="",
                    edited_content="",
                    status="processing",
                    failure_stage="summary",
                    failure_code="provider_error",
                    failure_message="Claude hết credit",
                ),
            ]
        )
        await session.commit()
        return active_field.id, inactive_field.id


@pytest.mark.asyncio
async def test_ui_field_directory_page_lists_fields_and_actions(client: AsyncClient, session_factory) -> None:
    active_field_id, inactive_field_id = await _seed_field_directory(session_factory)

    response = await client.get("/ui/fields")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "Danh mục Field" in body
    assert "Chiến sự thế giới" in body
    assert "Khoa học" in body
    assert 'href="/ui/fields/new"' in body
    assert f'href="/ui/fields/{active_field_id}/setup"' in body
    assert f'href="/ui/fields/{active_field_id}/policy"' in body
    assert f'href="/ui/fields/{inactive_field_id}/setup"' in body
    assert 'href="/ui/publishes"' in body
    assert "Sẵn sàng" in body
    assert "Chưa sẵn sàng" in body
    assert "Điều kiện bắt buộc" in body
    assert "Cảnh báo" in body
    assert "Đã tạo" in body
    assert "Đã thu thập" in body
    assert "Đã xử lý" in body
    assert "Chờ duyệt" in body
    assert "Đã duyệt" in body
    assert "Lỗi xử lý AI" in body
    assert "Tóm tắt AI thất bại" in body
    assert 'class="inline-flex items-center justify-center rounded-lg bg-gray-900' in body
    assert 'hx-get="/ui/fields"' in body
    assert 'name="q"' in body
    assert 'name="readiness"' in body
    assert 'name="lifecycle"' in body
    assert 'id="fields-table-region"' in body
    assert f'hx-delete="/ui/fields/{active_field_id}"' in body


@pytest.mark.asyncio
async def test_ui_field_directory_search_filters_results_and_updates_url(
    client: AsyncClient, session_factory
) -> None:
    await _seed_field_directory(session_factory)

    response = await client.get("/ui/fields?q=Khoa")

    assert response.status_code == 200
    body = response.text
    assert "Khoa học" in body
    assert "Chiến sự thế giới" not in body
    assert 'value="Khoa"' in body


@pytest.mark.asyncio
async def test_ui_field_directory_can_filter_by_readiness_and_lifecycle(
    client: AsyncClient, session_factory
) -> None:
    active_field_id, inactive_field_id = await _seed_field_directory(session_factory)

    response = await client.get(
        "/ui/fields",
        params={"readiness": "not_ready", "lifecycle": "inactive"},
        headers={"HX-Request": "true"},
    )

    assert response.status_code == 200
    body = response.text
    assert "Khoa học" in body
    assert f'/ui/fields/{inactive_field_id}/setup' in body
    assert "Chiến sự thế giới" not in body
    assert f'/ui/fields/{active_field_id}/setup' not in body


@pytest.mark.asyncio
async def test_ui_field_directory_search_returns_partial_for_htmx_requests(
    client: AsyncClient, session_factory
) -> None:
    await _seed_field_directory(session_factory)

    response = await client.get("/ui/fields?q=Khoa", headers={"HX-Request": "true"})

    assert response.status_code == 200
    body = response.text
    assert '<div id="fields-table-region"' in body
    assert "Khoa học" in body
    assert "Chiến sự thế giới" not in body
    assert "<html" not in body.lower()
    assert "Danh mục Field" not in body


@pytest.mark.asyncio
async def test_ui_field_directory_search_empty_state_mentions_query(
    client: AsyncClient, session_factory
) -> None:
    await _seed_field_directory(session_factory)

    response = await client.get("/ui/fields?q=KhongTonTai", headers={"HX-Request": "true"})

    assert response.status_code == 200
    body = response.text
    assert "Không tìm thấy Field phù hợp" in body
    assert "KhongTonTai" in body


@pytest.mark.asyncio
async def test_ui_field_directory_delete_removes_field(client: AsyncClient, session_factory) -> None:
    active_field_id, _ = await _seed_field_directory(session_factory)

    response = await client.delete(f"/ui/fields/{active_field_id}")

    assert response.status_code == 200
    assert response.text == ""

    async with session_factory() as session:
        field = await session.get(Package, active_field_id)
        assert field is None
