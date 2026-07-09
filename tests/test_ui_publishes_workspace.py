from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.config import settings
from src.core.db import Base, get_db_session
from src.core.models.processed_article import ProcessedArticle
from src.main import app as fastapi_app
from tests.test_review_api import _create_package, _create_processed_article


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'ui_publishes.db'}", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    yield session_factory
    await engine.dispose()


@pytest.fixture()
async def client(session_factory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path / "xml"))
    monkeypatch.setattr(settings, "cms_webhook_url", "")

    async def _override_db():
        async with session_factory() as db_session:
            yield db_session

    app: FastAPI = fastapi_app
    app.dependency_overrides[get_db_session] = _override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _seed_publish_workspace(session_factory) -> tuple[int, int]:
    async with session_factory() as session:
        field_a = await _create_package(session, "Field Publish A")
        field_b = await _create_package(session, "Field Publish B")
        field_a.test_group_chat_id = "-100111"
        await session.commit()
        await _create_processed_article(
            session,
            field_a,
            title="A approved 1",
            status="approved",
            approved_at=datetime(2026, 4, 9, 8, 0, tzinfo=timezone.utc),
        )
        await _create_processed_article(
            session,
            field_a,
            title="A approved 2",
            status="approved",
            approved_at=datetime(2026, 4, 9, 9, 0, tzinfo=timezone.utc),
        )
        await _create_processed_article(
            session,
            field_b,
            title="B approved 1",
            status="approved",
            approved_at=datetime(2026, 4, 9, 10, 0, tzinfo=timezone.utc),
        )
        await _create_processed_article(session, field_b, title="B published", status="published")
    return field_a.id, field_b.id


@pytest.mark.asyncio
async def test_ui_publishes_page_renders_grouped_approved_articles(client: AsyncClient, session_factory) -> None:
    field_a, field_b = await _seed_publish_workspace(session_factory)

    response = await client.get("/ui/publishes")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "Không gian xuất bản" in body
    assert "Field Publish A" in body
    assert "Field Publish B" in body
    assert "A approved 1" in body
    assert "A approved 2" in body
    assert "B approved 1" in body
    assert "B published" not in body
    assert f'hx-post="/ui/partials/publishes/{field_a}/run"' in body
    assert f'hx-post="/ui/partials/publishes/{field_b}/run"' in body
    assert 'name="article_ids"' in body
    assert 'name="channels"' in body
    assert 'name="xml_root_tag"' in body
    assert 'name="telegram_format"' in body
    assert "Telegram" in body
    assert 'hx-confirm="Bạn có chắc chắn muốn xuất bản các bài đã chọn?' in body


@pytest.mark.asyncio
async def test_ui_publishes_page_uses_required_htmx_indicator_and_groups_region(
    client: AsyncClient, session_factory
) -> None:
    field_a, _ = await _seed_publish_workspace(session_factory)

    response = await client.get("/ui/publishes")
    body = response.text

    assert 'id="publishes-groups-region"' in body
    assert f'hx-indicator="#publish-indicator-{field_a}"' in body
    assert f'id="publish-indicator-{field_a}"' in body
    assert 'hx-target="#publishes-groups-region"' in body
    assert 'hx-swap="outerHTML"' in body
    assert "Xuất bản các bài đã chọn" in body


@pytest.mark.asyncio
async def test_ui_publishes_page_can_filter_by_field(client: AsyncClient, session_factory) -> None:
    field_a, _ = await _seed_publish_workspace(session_factory)

    response = await client.get(f"/ui/publishes?field_id={field_a}")

    assert response.status_code == 200
    body = response.text
    assert "Field Publish A" in body
    assert "B approved 1" not in body
    assert f'hx-get="/ui/publishes?field_id={field_a}"' in body


@pytest.mark.asyncio
async def test_ui_publish_run_wrapper_can_publish_selected_subset_and_keep_remaining_articles(
    client: AsyncClient, session_factory
) -> None:
    field_a, _ = await _seed_publish_workspace(session_factory)
    async with session_factory() as session:
        article_id = (
            await session.scalars(
                select(ProcessedArticle.id)
                .where(ProcessedArticle.package_id == field_a, ProcessedArticle.status == "approved")
                .order_by(ProcessedArticle.id.asc())
            )
        ).first()

    response = await client.post(
        f"/ui/partials/publishes/{field_a}/run",
        content=(
            f"article_ids={article_id}&channels=xml&xml_root_tag=UpdatePlugContent&xml_article_tag=Article"
            "&xml_include_summary=true&xml_include_content=true&telegram_format=title_summary_link"
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert 'id="publishes-groups-region"' in body
    assert "Field Publish A" in body
    assert "A approved 1" not in body
    assert "A approved 2" in body
    assert "Field Publish B" in body
    assert 'hx-swap-oob="outerHTML:#publishes-feedback-region"' in body
    assert "Đã publish thành công" in body


@pytest.mark.asyncio
async def test_ui_publish_run_wrapper_requires_article_selection(
    client: AsyncClient, session_factory
) -> None:
    field_a, _ = await _seed_publish_workspace(session_factory)

    response = await client.post(
        f"/ui/partials/publishes/{field_a}/run",
        content="channels=xml&xml_root_tag=UpdatePlugContent&xml_article_tag=Article",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "Hãy chọn ít nhất một bài đã duyệt để xuất bản." in body


@pytest.mark.asyncio
async def test_ui_publish_run_wrapper_shows_channel_specific_failure_message(
    client: AsyncClient, session_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    field_a, _ = await _seed_publish_workspace(session_factory)
    async with session_factory() as session:
        article_id = (
            await session.scalars(
                select(ProcessedArticle.id)
                .where(ProcessedArticle.package_id == field_a, ProcessedArticle.status == "approved")
                .order_by(ProcessedArticle.id.asc())
            )
        ).first()
    monkeypatch.setattr(settings, "telegram_bot_token", "token-test")

    async def broken_send(*args, **kwargs):
        _ = (args, kwargs)
        raise RuntimeError("telegram down")

    monkeypatch.setattr("src.publishers.service._send_telegram_messages", broken_send)

    response = await client.post(
        f"/ui/partials/publishes/{field_a}/run",
        content=f"article_ids={article_id}&channels=telegram",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "telegram down" in body
    assert "Kênh telegram gặp lỗi" in body


@pytest.mark.asyncio
async def test_ui_publish_run_wrapper_shows_empty_state_when_last_group_is_published(
    client: AsyncClient, session_factory
) -> None:
    field_a, field_b = await _seed_publish_workspace(session_factory)
    async with session_factory() as session:
        field_a_ids = (
            await session.scalars(
                select(ProcessedArticle.id)
                .where(ProcessedArticle.package_id == field_a, ProcessedArticle.status == "approved")
                .order_by(ProcessedArticle.id.asc())
            )
        ).all()
        field_b_ids = (
            await session.scalars(
                select(ProcessedArticle.id)
                .where(ProcessedArticle.package_id == field_b, ProcessedArticle.status == "approved")
                .order_by(ProcessedArticle.id.asc())
            )
        ).all()

    first = await client.post(
        f"/ui/partials/publishes/{field_a}/run",
        content="&".join([*(f"article_ids={item}" for item in field_a_ids), "channels=xml"]),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    assert first.status_code == 200

    second = await client.post(
        f"/ui/partials/publishes/{field_b}/run",
        content="&".join([*(f"article_ids={item}" for item in field_b_ids), "channels=xml"]),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert second.status_code == 200
    body = second.text
    assert "Hiện chưa có bài viết nào đủ điều kiện xuất bản." in body
    assert "Đến Hàng đợi Duyệt bài" in body
    assert 'href="/ui/reviews"' in body
    assert 'id="publishes-groups-region"' in body
