from __future__ import annotations

import asyncio
from datetime import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.core.models.content_filter import ContentFilter
from src.core.models.editorial_rule import EditorialRule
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
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'ui_fields.db'}", echo=False, future=True)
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


async def _seed_field_setup(session_factory) -> int:
    async with session_factory() as session:
        field = Package(
            name="Thiết lập Field A",
            description="Mo ta field",
            keywords="the thao, bong da",
            output_folder="/tmp/xml/field-a",
            test_group_chat_id="-100123456",
            top_n_per_cycle=7,
            minimum_priority_score=80,
            collection_window_hours=36,
            is_active=False,
            is_paused=False,
        )
        session.add(field)
        await session.commit()
        await session.refresh(field)

        session.add_all(
            [
                FieldSource(
                    package_id=field.id,
                    source_name="RSS A",
                    platform="web",
                    source_kind="rss",
                    collection_method="rss_then_crawl",
                    entry_value="https://example.com/feed.xml",
                    priority=10,
                    enabled=True,
                    trust_tier="A",
                    is_experimental=False,
                ),
                ScheduleSlot(
                    package_id=field.id,
                    slot_name="Ban tin sang",
                    is_active=True,
                    deadline_time=time(8, 0),
                    timezone="Asia/Ho_Chi_Minh",
                    delivery_target="sms_xml_feed",
                    requires_manual_review=True,
                    collection_window_hours=24,
                    collection_cutoff_minutes_before_deadline=60,
                    dedup_lookback_hours=24,
                ),
                ContentFilter(
                    package_id=field.id,
                    rule_name="loc_dung_chu_de",
                    severity="hard_block",
                    instruction_text="Chi giu noi dung dung linh vuc.",
                    examples_positive="bai dung",
                    examples_negative="bai sai",
                    is_active=True,
                    sort_order=1,
                ),
                PriorityRule(
                    package_id=field.id,
                    rule_name="uu_tien",
                    instruction_text="Uu tien bai dung linh vuc.",
                    weight=10,
                    is_active=True,
                    sort_order=1,
                ),
                EditorialRule(
                    package_id=field.id,
                    rule_name="bien_tap",
                    instruction_text="Bien tap ngan gon.",
                    style_type="news",
                    is_active=True,
                    sort_order=1,
                ),
            ]
        )
        await session.commit()

        raw = RawArticle(
            title="Bai loi AI",
            url="https://example.com/bai-loi-ai",
            raw_content="Noi dung dang xu ly",
            published_at=None,
            source="example",
            source_type="rss",
            package_ids=[field.id],
            metadata_json={},
        )
        session.add(raw)
        await session.commit()
        await session.refresh(raw)
        session.add(
            RawArticle(
                title="Bai loi thu thap",
                url="https://example.com/bai-loi-thu-thap",
                raw_content="Tom tat RSS",
                published_at=None,
                source="RSS A",
                source_type="rss",
                package_ids=[field.id],
                metadata_json={},
                fetch_status="fetch_failed",
                normalization_status="not_attempted",
                acquisition_method="article_fetch",
            )
        )
        session.add(
            ProcessedArticle(
                raw_article_id=raw.id,
                package_id=field.id,
                summary="",
                edited_content="",
                status="processing",
                failure_stage="summary",
                failure_code="provider_error",
                failure_message="Claude hết credit",
            )
        )
        await session.commit()
        return field.id


@pytest.mark.asyncio
async def test_ui_field_setup_page_renders_workspace_shell(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.get(f"/ui/fields/{field_id}/setup")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "Thiết lập Field" in body
    assert "Thiết lập Field A" in body
    assert 'id="field-readiness-panel"' in body
    assert 'id="field-sources-section"' in body
    assert 'id="field-slots-section"' in body
    assert "+ Thêm Nguồn" in body
    assert "+ Thêm Mốc lịch" in body
    assert 'href="/ui/fields"' in body
    assert "Quay lại Danh mục Field" in body
    assert "Điều kiện Kích hoạt" in body
    assert "Điều kiện bắt buộc" in body
    assert "Khuyến nghị tối ưu" in body
    assert "Lỗi xử lý AI" in body
    assert "Tóm tắt AI thất bại" in body
    assert "Claude hết credit" in body
    assert "Lỗi thu thập gần đây" in body
    assert "Bai loi thu thap" in body
    assert "Số lượng bài thu thập mỗi chu kỳ" in body
    assert "Thiết lập vận hành" in body
    assert "Cấu hình API hệ thống" in body
    assert 'name="top_n_per_cycle"' in body
    assert 'name="output_folder"' in body
    assert 'name="test_group_chat_id"' in body
    assert 'hx-post="/ui/partials/fields/' in body
    assert "Tổng quan Policy" not in body
    assert f'href="/ui/fields/{field_id}/policy"' in body
    assert "Tiếp theo: Cấu hình AI (Policy)" in body


@pytest.mark.asyncio
async def test_ui_new_field_page_renders_creation_form(client: AsyncClient) -> None:
    response = await client.get("/ui/fields/new")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "Tạo Lĩnh vực mới" in body
    assert 'hx-post="/ui/fields/new"' in body
    assert 'hx-target="#field-create-form-region"' in body
    assert 'hx-swap="outerHTML"' in body
    assert "novalidate" in body
    assert 'name="name"' in body
    assert 'name="description"' in body
    assert 'id="field-create-form-region"' in body
    assert "Mô tả ngắn về phạm vi nội dung, mục tiêu vận hành (tối đa 500 ký tự)" in body
    assert 'href="/ui/ops"' in body


@pytest.mark.asyncio
async def test_ui_new_field_rejects_empty_name_and_rerenders_form(client: AsyncClient) -> None:
    response = await client.post(
        "/ui/fields/new",
        content="name=&description=Mo+ta",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "Tên lĩnh vực không được để trống" in body
    assert 'hx-post="/ui/fields/new"' in body
    assert "Mo ta" in body


@pytest.mark.asyncio
async def test_ui_new_field_rejects_empty_description_and_rerenders_form(client: AsyncClient) -> None:
    response = await client.post(
        "/ui/fields/new",
        content="name=Linh+vuc&description=",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "Mô tả chi tiết không được để trống" in body
    assert 'hx-post="/ui/fields/new"' in body
    assert "Linh vuc" in body


@pytest.mark.asyncio
async def test_ui_new_field_htmx_validation_error_returns_form_fragment(client: AsyncClient) -> None:
    response = await client.post(
        "/ui/fields/new",
        content="name=&description=",
        headers={
            "content-type": "application/x-www-form-urlencoded",
            "HX-Request": "true",
        },
    )

    assert response.status_code == 200
    body = response.text
    assert "<html" not in body.lower()
    assert 'id="field-create-form-region"' in body
    assert "Tên lĩnh vực không được để trống" in body
    assert "Mô tả chi tiết không được để trống" in body
    assert 'hx-target="#field-create-form-region"' in body
    assert 'hx-swap="outerHTML"' in body


@pytest.mark.asyncio
async def test_ui_new_field_creates_package_and_redirects_to_setup(client: AsyncClient, session_factory) -> None:
    response = await client.post(
        "/ui/fields/new",
        content="name=Linh+vuc+moi&description=Mo+ta+chi+tiet",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    assert response.headers["hx-redirect"].startswith("/ui/fields/")
    assert response.headers["hx-redirect"].endswith("/setup")
    assert response.text == ""

    field_id = int(response.headers["hx-redirect"].split("/")[3])
    async with session_factory() as session:
        field = await session.get(Package, field_id)
        assert field is not None
        assert field.name == "Linh vuc moi"
        assert field.description == "Mo ta chi tiet"
        assert field.is_active is False
        assert field.is_paused is False


@pytest.mark.asyncio
async def test_ui_new_field_rejects_name_longer_than_database_limit(client: AsyncClient) -> None:
    response = await client.post(
        "/ui/fields/new",
        content=f"name={'a' * 256}&description=Mo+ta",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "Tên lĩnh vực không được vượt quá 255 ký tự" in body
    assert 'hx-post="/ui/fields/new"' in body


@pytest.mark.asyncio
async def test_ui_new_field_rejects_description_longer_than_ui_limit(client: AsyncClient) -> None:
    response = await client.post(
        "/ui/fields/new",
        content=f"name=Linh+vuc&description={'a' * 501}",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "Mô tả chi tiết không được vượt quá 500 ký tự" in body
    assert 'hx-post="/ui/fields/new"' in body


@pytest.mark.asyncio
async def test_ui_field_setup_page_renders_existing_sources_and_slots(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.get(f"/ui/fields/{field_id}/setup")

    body = response.text
    assert "RSS A" in body
    assert "rss_then_crawl" in body
    assert "Ban tin sang" in body
    assert "08:00:00" in body
    assert "sms_xml_feed" in body


@pytest.mark.asyncio
async def test_ui_field_source_form_partial_renders_inline_form(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.get(f"/ui/partials/fields/{field_id}/source-form")

    assert response.status_code == 200
    body = response.text
    assert 'id="field-source-form-region"' in body
    assert 'name="source_name"' in body
    assert 'name="platform"' in body
    assert 'name="collection_method"' in body
    assert 'id="field-source-platform-config"' in body
    assert f'hx-post="/ui/partials/fields/{field_id}/sources"' in body
    assert "Lưu nguồn" in body
    assert "Hủy" in body


@pytest.mark.asyncio
async def test_ui_field_source_form_renders_x_platform_specific_config(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.get(f"/ui/partials/fields/{field_id}/source-form?platform=x")

    assert response.status_code == 200
    body = response.text
    assert "Tài khoản X" in body
    assert 'name="x_handle"' in body
    assert 'name="x_collection_mode"' in body
    assert 'name="x_include_reposts"' in body
    assert 'name="x_include_replies"' in body


@pytest.mark.asyncio
async def test_ui_field_slot_form_partial_renders_inline_form(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.get(f"/ui/partials/fields/{field_id}/slot-form")

    assert response.status_code == 200
    body = response.text
    assert 'id="field-slot-form-region"' in body
    assert 'name="slot_name"' in body
    assert 'name="deadline_time"' in body
    assert 'name="delivery_target"' in body
    assert f'hx-post="/ui/partials/fields/{field_id}/slots"' in body
    assert "Lưu mốc lịch" in body
    assert "Hủy" in body


@pytest.mark.asyncio
async def test_ui_create_source_wrapper_returns_oob_readiness_refresh(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.post(
        f"/ui/partials/fields/{field_id}/sources",
        content=(
            "source_name=RSS+B&platform=web&source_kind=rss&collection_method=rss_then_crawl"
            "&entry_value=https%3A%2F%2Fexample.com%2Ffeed-b.xml&priority=20&enabled=true"
            "&trust_tier=B&is_experimental=false"
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "RSS B" in body
    assert 'hx-swap-oob=' in body
    assert 'outerHTML:#field-sources-section' in body
    assert 'field-readiness-panel' in body


@pytest.mark.asyncio
async def test_ui_update_field_settings_updates_operational_configuration(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.post(
        f"/ui/partials/fields/{field_id}/settings",
        content=(
            "description=Mo+ta+moi&keywords=the+thao%2C+bong+da&top_n_per_cycle=12"
            "&minimum_priority_score=85&collection_window_hours=48"
            "&output_folder=%2Fvar%2Foutput%2Fsports&collect_schedule=*/30+*+*+*+*"
            "&process_schedule=0+*+*+*+*&publish_schedule=15+*+*+*+*"
            "&test_group_chat_id=-100998877"
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "field-operational-settings" in body
    assert "field-readiness-panel" in body

    async with session_factory() as session:
        field = await session.get(Package, field_id)
        assert field is not None
        assert field.top_n_per_cycle == 12
        assert field.minimum_priority_score == 85
        assert field.collection_window_hours == 48
        assert field.output_folder == "/var/output/sports"
        assert field.test_group_chat_id == "-100998877"


@pytest.mark.asyncio
async def test_ui_create_x_source_maps_platform_specific_fields(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.post(
        f"/ui/partials/fields/{field_id}/sources",
        content=(
            "source_name=X+Official&platform=x&x_handle=%40liveinfo_news"
            "&x_collection_mode=timeline&x_include_reposts=true&x_include_replies=false"
            "&priority=90&trust_tier=A&enabled=true&is_experimental=false"
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200

    async with session_factory() as session:
        rows = (
            await session.execute(
                select(FieldSource)
                .where(FieldSource.package_id == field_id, FieldSource.platform == "x")
                .order_by(FieldSource.id.desc())
            )
        ).scalars().all()
        assert rows
        source = rows[0]
        assert source.source_kind == "x_account"
        assert source.collection_method == "official_api_poll"
        assert source.entry_value == "@liveinfo_news"
        assert "X mode: timeline" in (source.notes or "")


@pytest.mark.asyncio
async def test_ui_create_slot_wrapper_returns_oob_readiness_refresh(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.post(
        f"/ui/partials/fields/{field_id}/slots",
        content=(
            "slot_name=Ban+tin+trua&is_active=true&deadline_time=12%3A00%3A00"
            "&timezone=Asia%2FHo_Chi_Minh&delivery_target=app_push_feed"
            "&requires_manual_review=true&collection_window_hours=24"
            "&collection_cutoff_minutes_before_deadline=45&dedup_lookback_hours=24"
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "Ban tin trua" in body
    assert 'outerHTML:#field-slots-section' in body
    assert 'field-readiness-panel' in body


@pytest.mark.asyncio
async def test_ui_create_source_wrapper_rerenders_form_for_invalid_numeric_input(
    client: AsyncClient, session_factory
) -> None:
    field_id = await _seed_field_setup(session_factory)

    response = await client.post(
        f"/ui/partials/fields/{field_id}/sources",
        content=(
            "source_name=RSS+B&platform=web&source_kind=rss&collection_method=rss_then_crawl"
            "&entry_value=https%3A%2F%2Fexample.com%2Ffeed-b.xml&priority=abc&enabled=true"
            "&trust_tier=B&is_experimental=false"
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert 'id="field-source-form-region"' in body
    assert "valid integer" in body.lower()


@pytest.mark.asyncio
async def test_ui_create_source_wrapper_preserves_404_for_missing_field(client: AsyncClient) -> None:
    response = await client.post(
        "/ui/partials/fields/9999/sources",
        content=(
            "source_name=RSS+B&platform=web&source_kind=rss&collection_method=rss_then_crawl"
            "&entry_value=https%3A%2F%2Fexample.com%2Ffeed-b.xml&priority=20&enabled=true"
            "&trust_tier=B&is_experimental=false"
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 404
