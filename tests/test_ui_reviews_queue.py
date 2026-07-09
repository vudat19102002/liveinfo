from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import select

from src.core.db import Base, get_db_session
from src.core.models.package import Package
from src.core.models.priority_rule import PriorityRule
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.main import app as fastapi_app
from tests.test_review_api import _create_package, _create_processed_article


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'ui_reviews.db'}", echo=False, future=True)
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


async def _seed_review_queue(session_factory) -> tuple[int, int]:
    async with session_factory() as session:
        field = await _create_package(session, "Field Queue")
        pending = await _create_processed_article(session, field, title="Cho duyet 1", status="pending_review")
        await _create_processed_article(session, field, title="Da duyet", status="approved")
        second = await _create_processed_article(session, field, title="Cho duyet 2", status="pending_review")
    return pending.id, second.id


@pytest.mark.asyncio
async def test_ui_reviews_page_renders_pending_articles_and_actions(client: AsyncClient, session_factory) -> None:
    first_id, _ = await _seed_review_queue(session_factory)

    response = await client.get("/ui/reviews")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text

    assert "Hàng đợi duyệt bài" in body
    assert "Cho duyet 1" in body
    assert "Cho duyet 2" in body
    assert "Da duyet" not in body
    assert "Chọn Field để duyệt tập trung" in body
    assert "Tom tat Cho duyet 1" in body
    assert "Noi dung Cho duyet 1" in body
    assert f'hx-post="/ui/partials/reviews/{first_id}/approve"' in body
    assert 'hx-swap="delete"' in body
    assert f'hx-get="/ui/partials/reviews/{first_id}/reject-form"' in body
    assert f'hx-get="/ui/partials/reviews/{first_id}/edit-drawer"' in body


@pytest.mark.asyncio
async def test_ui_reviews_page_filters_queue_by_selected_field_and_sorts_by_source_publish_time(
    client: AsyncClient, session_factory
) -> None:
    async with session_factory() as session:
        field_a = Package(
            name="Field Alpha",
            description="Tin the thao quoc te",
            keywords="bong da, cup",
            is_active=True,
            is_paused=False,
        )
        field_b = Package(
            name="Field Beta",
            description="Tin cong nghe",
            keywords="ai, startup",
            is_active=True,
            is_paused=False,
        )
        session.add_all([field_a, field_b])
        await session.commit()
        await session.refresh(field_a)
        await session.refresh(field_b)

        session.add(
            PriorityRule(
                package_id=field_a.id,
                rule_name="uu_tien_the_thao",
                instruction_text="Uu tien bong da va cup chau Au",
                is_active=True,
                sort_order=1,
            )
        )
        await session.commit()

        latest_raw = RawArticle(
            title="Cup chau Au nong len",
            url="https://example.com/cup-chau-au",
            raw_content="Tin bong da cup chau Au va cau thu noi bat",
            published_at=datetime(2026, 4, 13, 11, 30, tzinfo=timezone.utc),
            source="example sports",
            source_type="web",
            package_ids=[field_a.id],
            metadata_json={},
        )
        older_raw = RawArticle(
            title="Bong da ngay hom qua",
            url="https://example.com/bong-da-hom-qua",
            raw_content="Tong hop bong da va lich thi dau",
            published_at=datetime(2026, 4, 12, 9, 0, tzinfo=timezone.utc),
            source="example sports",
            source_type="web",
            package_ids=[field_a.id],
            metadata_json={},
        )
        other_field_raw = RawArticle(
            title="AI moi cua startup",
            url="https://example.com/ai-startup",
            raw_content="Tin cong nghe va startup",
            published_at=datetime(2026, 4, 13, 8, 0, tzinfo=timezone.utc),
            source="example tech",
            source_type="web",
            package_ids=[field_b.id],
            metadata_json={},
        )
        session.add_all([latest_raw, older_raw, other_field_raw])
        await session.commit()
        await session.refresh(latest_raw)
        await session.refresh(older_raw)
        await session.refresh(other_field_raw)

        session.add_all(
            [
                ProcessedArticle(
                    raw_article_id=latest_raw.id,
                    package_id=field_a.id,
                    summary="Tom tat moi nhat",
                    edited_content="Noi dung moi nhat",
                    status="pending_review",
                    standards_checked=True,
                    standards_passed=True,
                ),
                ProcessedArticle(
                    raw_article_id=older_raw.id,
                    package_id=field_a.id,
                    summary="Tom tat cu hon",
                    edited_content="Noi dung cu hon",
                    status="pending_review",
                    standards_checked=True,
                    standards_passed=True,
                ),
                ProcessedArticle(
                    raw_article_id=other_field_raw.id,
                    package_id=field_b.id,
                    summary="Tom tat cong nghe",
                    edited_content="Noi dung cong nghe",
                    status="pending_review",
                    standards_checked=True,
                    standards_passed=True,
                ),
            ]
        )
        await session.commit()

        article_ids = (
            await session.scalars(
                select(ProcessedArticle.id)
                .where(ProcessedArticle.package_id == field_a.id)
                .order_by(ProcessedArticle.id.asc())
            )
        ).all()

    response = await client.get(f"/ui/reviews?field_id={field_a.id}")

    assert response.status_code == 200
    body = response.text
    assert "Field Alpha" in body
    assert "Field Beta" in body
    assert "2 bài chờ duyệt" in body
    assert "Cup chau Au nong len" in body
    assert "Bong da ngay hom qua" in body
    assert "AI moi cua startup" not in body
    assert "Nguồn gốc" in body
    assert "Đăng trên nguồn" in body
    assert "Điểm ưu tiên" in body
    assert "https://example.com/cup-chau-au" in body
    assert "2026-04-13 11:30 UTC" in body
    assert f'hx-get="/ui/reviews?field_id={field_a.id}"' in body
    assert body.index("Cup chau Au nong len") < body.index("Bong da ngay hom qua")
    assert f'hx-post="/ui/partials/reviews/{article_ids[0]}/approve"' in body


@pytest.mark.asyncio
async def test_ui_reviews_page_returns_partial_region_for_htmx_field_switch(
    client: AsyncClient, session_factory
) -> None:
    first_id, _ = await _seed_review_queue(session_factory)
    async with session_factory() as session:
        field_id = await session.scalar(select(ProcessedArticle.package_id).where(ProcessedArticle.id == first_id))

    response = await client.get("/ui/reviews", params={"field_id": field_id}, headers={"HX-Request": "true"})

    assert response.status_code == 200
    body = response.text
    assert '<div id="review-queue-region"' in body
    assert "<html" not in body.lower()
    assert "Hàng đợi duyệt bài" not in body
    assert f'hx-get="/ui/partials/reviews/{first_id}/edit-drawer"' in body


@pytest.mark.asyncio
async def test_ui_reviews_page_shows_processing_failure_notice_separate_from_pending_queue(
    client: AsyncClient, session_factory
) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field Loi AI")
        pending = await _create_processed_article(session, field, title="Cho duyet on", status="pending_review")
        raw_failed = RawArticle(
            title="Bai loi summary",
            url="https://example.com/bai-loi-summary",
            raw_content="Noi dung dang xu ly",
            published_at=datetime(2026, 4, 14, 1, 0, tzinfo=timezone.utc),
            source="example",
            source_type="web",
            package_ids=[field.id],
            metadata_json={},
        )
        session.add(raw_failed)
        await session.commit()
        await session.refresh(raw_failed)
        session.add(
            ProcessedArticle(
                raw_article_id=raw_failed.id,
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

    response = await client.get(f"/ui/reviews?field_id={field.id}")

    assert response.status_code == 200
    body = response.text
    assert "Cho duyet on" in body
    assert "Bai loi summary" in body
    assert "Tóm tắt AI thất bại" in body
    assert "Claude hết credit" in body
    assert "Bài lỗi đang dừng ở bước xử lý, chưa vào hàng đợi duyệt." in body
    assert f'hx-post="/ui/partials/reviews/{pending.id}/approve"' in body


@pytest.mark.asyncio
async def test_ui_reviews_reject_form_fragment_renders_inline_controls(client: AsyncClient, session_factory) -> None:
    first_id, _ = await _seed_review_queue(session_factory)

    response = await client.get(f"/ui/partials/reviews/{first_id}/reject-form")
    assert response.status_code == 200
    body = response.text

    assert 'placeholder="Nhập lý do loại..."' in body
    assert "required" in body
    assert "Xác nhận Loại" in body
    assert "Hủy" in body
    assert f'hx-post="/ui/partials/reviews/{first_id}/reject"' in body
    assert f'hx-target="#reject-error-{first_id}"' in body
    assert 'hx-swap="innerHTML"' in body
    assert f'hx-get="/ui/partials/reviews/{first_id}/reject-actions"' in body


@pytest.mark.asyncio
async def test_ui_reviews_edit_drawer_fragment_renders_prefilled_form(client: AsyncClient, session_factory) -> None:
    first_id, _ = await _seed_review_queue(session_factory)

    response = await client.get(f"/ui/partials/reviews/{first_id}/edit-drawer")
    assert response.status_code == 200
    body = response.text

    assert "Sửa nội dung bài viết" in body
    assert "Cho duyet 1" in body
    assert "Noi dung Cho duyet 1" in body
    assert "textarea" in body
    assert f'hx-post="/ui/partials/reviews/{first_id}/save-edit"' in body
    assert "Lưu nội dung" in body
    assert 'id="review-edit-drawer"' in body


@pytest.mark.asyncio
async def test_ui_reviews_empty_drawer_fragment_renders_shell(client: AsyncClient) -> None:
    response = await client.get("/ui/partials/reviews/edit-drawer/empty")
    assert response.status_code == 200
    body = response.text

    assert 'id="review-edit-drawer"' in body
    assert "Chọn một bài viết để sửa" in body
