from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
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


async def _create_package(session: AsyncSession, name: str) -> Package:
    package = Package(name=name, description=f"Mo ta {name}", is_active=False, is_paused=False)
    session.add(package)
    await session.commit()
    await session.refresh(package)
    return package


async def _create_processed_article(
    session: AsyncSession,
    package: Package,
    *,
    title: str,
    status: str = "pending_review",
    reject_reason: str | None = None,
    approved_at: datetime | None = None,
) -> ProcessedArticle:
    raw = RawArticle(
        title=title,
        url=f"https://example.com/{title.replace(' ', '-').lower()}",
        raw_content="raw",
        published_at=datetime(2026, 4, 7, 8, 0, tzinfo=timezone.utc),
        source="manual",
        source_type="rss",
        package_ids=[package.id],
        metadata_json={},
    )
    session.add(raw)
    await session.commit()
    await session.refresh(raw)

    article = ProcessedArticle(
        raw_article_id=raw.id,
        package_id=package.id,
        summary=f"Tom tat {title}",
        edited_content=f"Noi dung {title}",
        status=status,
        standards_checked=True,
        standards_passed=True,
        reject_reason=reject_reason,
        approved_at=approved_at,
    )
    session.add(article)
    await session.commit()
    await session.refresh(article)
    return article


@pytest.mark.asyncio
async def test_list_pending_reviews_returns_only_pending_and_supports_field_filter(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field_a = await _create_package(session, "Field A")
        field_b = await _create_package(session, "Field B")
        await _create_processed_article(session, field_a, title="A pending", status="pending_review")
        await _create_processed_article(session, field_a, title="A approved", status="approved")
        await _create_processed_article(session, field_b, title="B pending", status="pending_review")

    response = await client.get("/reviews/pending")
    assert response.status_code == 200
    payload = response.json()
    assert [item["title"] for item in payload["items"]] == ["A pending", "B pending"]

    filtered = await client.get(f"/reviews/pending?field_id={field_a.id}")
    assert filtered.status_code == 200
    filtered_payload = filtered.json()
    assert [item["title"] for item in filtered_payload["items"]] == ["A pending"]


@pytest.mark.asyncio
async def test_list_pending_reviews_excludes_articles_with_processing_failure_metadata(
    client: AsyncClient, session_factory
) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field Fail Closed")
        healthy = await _create_processed_article(session, field, title="Sẵn sàng duyệt", status="pending_review")
        failed = await _create_processed_article(session, field, title="Lỗi AI", status="pending_review")
        failed.failure_stage = "summary"
        failed.failure_code = "provider_error"
        failed.failure_message = "Claude hết credit"
        await session.commit()

    response = await client.get("/reviews/pending")

    assert response.status_code == 200
    payload = response.json()
    assert [item["id"] for item in payload["items"]] == [healthy.id]


@pytest.mark.asyncio
async def test_approve_review_marks_article_approved(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field Review")
        article = await _create_processed_article(session, field, title="Cho duyet", status="pending_review")

    response = await client.post(f"/reviews/{article.id}/approve")

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Đã duyệt bài"
    assert payload["article"]["status"] == "approved"
    assert payload["article"]["approved_at"] is not None


@pytest.mark.asyncio
async def test_reject_review_marks_article_rejected_with_reason(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field Review")
        article = await _create_processed_article(session, field, title="Sai chu de", status="pending_review")

    response = await client.post(f"/reviews/{article.id}/reject", json={"reason": "Sai nội dung"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Đã từ chối bài"
    assert payload["article"]["status"] == "rejected"
    assert payload["article"]["reject_reason"] == "Sai nội dung"


@pytest.mark.asyncio
async def test_edit_review_updates_content_when_not_published(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field Review")
        article = await _create_processed_article(session, field, title="Can sua", status="pending_review")

    response = await client.patch(
        f"/reviews/{article.id}/content",
        json={"edited_content": "Noi dung da sua"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Đã cập nhật nội dung bài"
    assert payload["article"]["edited_content"] == "Noi dung da sua"
    assert payload["article"]["status"] == "pending_review"


@pytest.mark.asyncio
async def test_approve_review_rejects_non_pending_article(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field Review")
        article = await _create_processed_article(
            session,
            field,
            title="Da duyet",
            status="approved",
            approved_at=datetime.now(timezone.utc),
        )

    response = await client.post(f"/reviews/{article.id}/approve")

    assert response.status_code == 400
    assert response.json()["message"] == "Bài hiện không ở trạng thái chờ duyệt"


@pytest.mark.asyncio
async def test_approve_review_rejects_article_with_processing_failure_metadata(
    client: AsyncClient, session_factory
) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field Review")
        article = await _create_processed_article(session, field, title="Dang loi AI", status="pending_review")
        article.failure_stage = "edit"
        article.failure_code = "provider_error"
        article.failure_message = "Editor unavailable"
        await session.commit()

    response = await client.post(f"/reviews/{article.id}/approve")

    assert response.status_code == 400
    assert response.json()["message"] == "Bài chưa hoàn tất xử lý AI, không thể duyệt"


@pytest.mark.asyncio
async def test_edit_review_rejects_published_article(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field Review")
        article = await _create_processed_article(session, field, title="Da publish", status="published")

    response = await client.patch(
        f"/reviews/{article.id}/content",
        json={"edited_content": "Noi dung moi"},
    )

    assert response.status_code == 400
    assert response.json()["message"] == "Bài đã xuất bản, không thể chỉnh sửa"
