from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.config import settings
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
    status: str = "approved",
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
        approved_at=approved_at or datetime(2026, 4, 7, 9, 0, tzinfo=timezone.utc),
    )
    session.add(article)
    await session.commit()
    await session.refresh(article)
    return article


@pytest.mark.asyncio
async def test_list_publish_approved_returns_only_approved_unpublished_and_supports_field_filter(client: AsyncClient, session_factory) -> None:
    async with session_factory() as session:
        field_a = await _create_package(session, "Field A")
        field_b = await _create_package(session, "Field B")
        await _create_processed_article(session, field_a, title="A approved", status="approved")
        published = await _create_processed_article(session, field_a, title="A published", status="published")
        published.published_at = datetime(2026, 4, 7, 10, 0, tzinfo=timezone.utc)
        await session.commit()
        await _create_processed_article(session, field_b, title="B approved", status="approved")

    response = await client.get("/publishes/approved")
    assert response.status_code == 200
    payload = response.json()
    assert [item["title"] for item in payload["items"]] == ["A approved", "B approved"]

    filtered = await client.get(f"/publishes/approved?field_id={field_a.id}")
    assert filtered.status_code == 200
    filtered_payload = filtered.json()
    assert [item["title"] for item in filtered_payload["items"]] == ["A approved"]


@pytest.mark.asyncio
async def test_run_publish_for_field_marks_only_target_field_published(client: AsyncClient, session_factory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    async with session_factory() as session:
        field_a = await _create_package(session, "Field A")
        field_b = await _create_package(session, "Field B")
        article_a = await _create_processed_article(session, field_a, title="A approved", status="approved")
        article_b = await _create_processed_article(session, field_b, title="B approved", status="approved")

    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path))

    response = await client.post(f"/publishes/{field_a.id}/run")

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Đã publish thành công"
    assert payload["field_id"] == field_a.id
    assert payload["result"]["published"] == 1
    assert payload["result"]["files"] == 1
    assert payload["result"]["failed"] == 0

    async with session_factory() as session:
        updated_a = await session.get(ProcessedArticle, article_a.id)
        updated_b = await session.get(ProcessedArticle, article_b.id)
        assert updated_a is not None and updated_a.status == "published"
        assert updated_b is not None and updated_b.status == "approved"


@pytest.mark.asyncio
async def test_run_publish_for_field_returns_clear_message_when_no_articles_ready(client: AsyncClient, session_factory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field Empty")

    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path))

    response = await client.post(f"/publishes/{field.id}/run")

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Không có bài nào sẵn sàng để publish"
    assert payload["field_id"] == field.id
    assert payload["result"] == {"published": 0, "files": 0, "failed": 0, "errors": []}


@pytest.mark.asyncio
async def test_run_publish_for_field_returns_structured_channel_failure_without_marking_article_published(
    client: AsyncClient, session_factory, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    async with session_factory() as session:
        field = await _create_package(session, "Field XML Fail")
        article = await _create_processed_article(session, field, title="Canh bao xml", status="approved")

    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path))
    from pathlib import Path as _Path
    original_write_text = _Path.write_text

    def broken_write_text(self: _Path, *args, **kwargs):
        if self.name.endswith(".xml"):
            raise OSError("disk full")
        return original_write_text(self, *args, **kwargs)

    monkeypatch.setattr(_Path, "write_text", broken_write_text)

    response = await client.post(f"/publishes/{field.id}/run")

    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "disk full"
    assert payload["result"]["published"] == 0
    assert payload["result"]["files"] == 0
    assert payload["result"]["failed"] == 1
    assert payload["result"]["errors"][0]["channel"] == "xml"
    assert payload["result"]["errors"][0]["failure_code"] == "publish_xml_failed"

    async with session_factory() as session:
        refreshed = await session.get(ProcessedArticle, article.id)
        assert refreshed is not None
        assert refreshed.status == "approved"
        assert refreshed.published_at is None
