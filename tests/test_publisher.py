from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.config import settings
from src.core.db import Base
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.publishers import service


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db_session:
        yield db_session

    await engine.dispose()


async def _create_package(session: AsyncSession, *, name: str = "Goi phat song") -> Package:
    package = Package(name=name, description="Mo ta goi phat song")
    session.add(package)
    await session.commit()
    await session.refresh(package)
    return package


async def _create_processed_article(
    session: AsyncSession,
    package: Package,
    *,
    title: str = "Tin moi",
    summary: str = "Tom tat noi dung",
    edited_content: str = "Noi dung da chinh sua",
) -> ProcessedArticle:
    raw_article = RawArticle(
        title=title,
        url=f"https://example.com/{title.replace(' ', '-').lower()}",
        raw_content="Raw content",
        published_at=datetime(2026, 4, 5, 10, 0, tzinfo=timezone.utc),
        source="manual",
        source_type="rss",
        package_ids=[package.id],
        metadata_json={},
    )
    session.add(raw_article)
    await session.commit()
    await session.refresh(raw_article)

    processed = ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package.id,
        summary=summary,
        edited_content=edited_content,
        status="approved",
        standards_checked=True,
        standards_passed=True,
        length_chars=len(edited_content),
        approved_at=datetime(2026, 4, 5, 11, 0, tzinfo=timezone.utc),
    )
    session.add(processed)
    await session.commit()
    await session.refresh(processed)
    return processed


@pytest.mark.asyncio
async def test_render_package_xml_contains_expected_structure(session: AsyncSession) -> None:
    package = await _create_package(session)
    processed = await _create_processed_article(session, package)
    raw_titles = {processed.id: "Tin moi"}

    xml = service.render_package_xml(
        package,
        [processed],
        generated_at=datetime(2026, 4, 5, 12, 34, tzinfo=timezone.utc),
        raw_titles=raw_titles,
    )

    root = ET.fromstring(xml)
    assert root.tag == "UpdatePlugContent"
    assert root.findtext("CelltickParserVersion") == "1.0"
    assert root.findtext("Package/PackageId") == str(package.id)
    assert root.findtext("Package/PackageName") == package.name
    assert root.findtext("Article/Index") == "1"
    assert root.findtext("Article/Title") == "Tin moi"
    assert root.findtext("Article/Content") == processed.edited_content
    assert root.findtext("Article/BeforeTheClickMessage/Content") == processed.summary
    assert root.findtext("Article/RegularBTCMessage/Content") == processed.edited_content
    assert root.findtext("Article/BeforeTheClickMessage/Menu/MenuItem/ItemText") == "Tin moi"
    assert (
        root.findtext(
            "Article/BeforeTheClickMessage/Menu/MenuItem/ItemAction/AdditionalServiceType/ServiceKey"
        )
        == f"package-{package.id}"
    )
    service.validate_xml(xml)


@pytest.mark.asyncio
async def test_publish_approved_writes_xml_and_marks_articles_published(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    package = await _create_package(session, name="Goi test publish")
    processed = await _create_processed_article(session, package)
    fixed_timestamp = datetime(2026, 4, 5, 12, 34, tzinfo=timezone.utc)

    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path))

    result = await service.publish_approved_articles(session, generated_at=fixed_timestamp)

    assert result["published"] == 1
    assert result["files"] == 1
    assert result["failed"] == 0

    output_file = tmp_path / f"package_{package.id}_202604051234.xml"
    assert output_file.exists()
    xml = output_file.read_text(encoding="utf-8")
    root = ET.fromstring(xml)
    assert root.tag == "UpdatePlugContent"
    assert root.findtext("Article/Title") == "Tin moi"
    assert root.findtext("Article/Content") == "Noi dung da chinh sua"

    updated = await session.get(ProcessedArticle, processed.id)
    assert updated is not None
    assert updated.status == "published"
    assert updated.published_at == fixed_timestamp


@pytest.mark.asyncio
async def test_publish_approved_for_package_only_publishes_target_field(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    package_a = await _create_package(session, name="Field A")
    package_b = await _create_package(session, name="Field B")
    article_a = await _create_processed_article(session, package_a, title="A1")
    article_b = await _create_processed_article(session, package_b, title="B1")
    fixed_timestamp = datetime(2026, 4, 5, 13, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path))

    result = await service.publish_approved_articles_for_package(
        session,
        package_id=package_a.id,
        generated_at=fixed_timestamp,
    )

    assert result["published"] == 1
    assert result["files"] == 1
    assert result["failed"] == 0

    output_file = tmp_path / f"package_{package_a.id}_202604051300.xml"
    assert output_file.exists()
    assert not (tmp_path / f"package_{package_b.id}_202604051300.xml").exists()

    updated_a = await session.get(ProcessedArticle, article_a.id)
    updated_b = await session.get(ProcessedArticle, article_b.id)
    assert updated_a is not None
    assert updated_a.status == "published"
    assert updated_b is not None
    assert updated_b.status == "approved"

    remaining = (await session.scalars(select(ProcessedArticle).where(ProcessedArticle.status == "approved"))).all()
    assert [item.id for item in remaining] == [article_b.id]


@pytest.mark.asyncio
async def test_render_package_xml_strips_markdown_from_published_content(session: AsyncSession) -> None:
    package = await _create_package(session)
    processed = await _create_processed_article(
        session,
        package,
        title="Tieu de bai",
        summary="Tom tat",
        edited_content="# Tieu de bai\n\n**Doan mo dau**\n\n- Y 1\n- Y 2",
    )

    xml = service.render_package_xml(
        package,
        [processed],
        generated_at=datetime(2026, 4, 5, 12, 34, tzinfo=timezone.utc),
        raw_titles={processed.id: "Tieu de bai"},
    )

    root = ET.fromstring(xml)
    assert root.findtext("Article/Content") == "Tieu de bai Doan mo dau Y 1 Y 2"


@pytest.mark.asyncio
async def test_render_package_xml_supports_custom_runtime_format(session: AsyncSession) -> None:
    package = await _create_package(session)
    processed = await _create_processed_article(session, package, title="Tin XML tuy bien")

    xml = service.render_package_xml(
        package,
        [processed],
        generated_at=datetime(2026, 4, 5, 12, 34, tzinfo=timezone.utc),
        raw_titles={processed.id: "Tin XML tuy bien"},
        xml_format=service.XMLFormatConfig(
            root_tag="LiveInfoFeed",
            article_tag="Entry",
            include_summary=False,
            include_content=True,
        ),
    )

    root = ET.fromstring(xml)
    assert root.tag == "LiveInfoFeed"
    assert root.findtext("Package/PackageName") == package.name
    assert root.findtext("Entry/Title") == "Tin XML tuy bien"
    assert root.find("Entry/Summary") is None
    assert root.findtext("Entry/Content") == processed.edited_content


@pytest.mark.asyncio
async def test_publish_approved_for_package_can_publish_selected_article_ids_only(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    package = await _create_package(session, name="Field subset")
    selected = await _create_processed_article(session, package, title="Duoc chon")
    remaining = await _create_processed_article(session, package, title="Con lai")
    fixed_timestamp = datetime(2026, 4, 5, 13, 30, tzinfo=timezone.utc)

    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path))

    result = await service.publish_approved_articles_for_package(
        session,
        package_id=package.id,
        generated_at=fixed_timestamp,
        article_ids=[selected.id],
    )

    assert result["published"] == 1
    assert result["files"] == 1
    assert result["failed"] == 0

    updated_selected = await session.get(ProcessedArticle, selected.id)
    updated_remaining = await session.get(ProcessedArticle, remaining.id)
    assert updated_selected is not None and updated_selected.status == "published"
    assert updated_remaining is not None and updated_remaining.status == "approved"


@pytest.mark.asyncio
async def test_publish_approved_for_package_keeps_articles_approved_when_xml_write_fails(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    package = await _create_package(session, name="Field XML fail")
    article = await _create_processed_article(session, package, title="XML loi")
    article_id = article.id
    fixed_timestamp = datetime(2026, 4, 5, 14, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path))
    original_write_text = Path.write_text

    def broken_write_text(self: Path, *args, **kwargs):
        if self.name.endswith(".xml"):
            raise OSError("disk full")
        return original_write_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", broken_write_text)

    result = await service.publish_approved_articles_for_package(
        session,
        package_id=package.id,
        generated_at=fixed_timestamp,
    )

    assert result["published"] == 0
    assert result["files"] == 0
    assert result["failed"] == 1
    assert result["errors"][0]["channel"] == "xml"
    assert result["errors"][0]["failure_code"] == "publish_xml_failed"
    assert "disk full" in result["errors"][0]["failure_message"]

    refreshed = await session.get(ProcessedArticle, article_id)
    assert refreshed is not None
    assert refreshed.status == "approved"
    assert refreshed.published_at is None


@pytest.mark.asyncio
async def test_publish_approved_for_package_keeps_articles_approved_when_telegram_send_fails(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    package = await _create_package(session, name="Field Telegram fail")
    package.test_group_chat_id = "-100123"
    await session.commit()
    article = await _create_processed_article(session, package, title="Telegram loi")
    article_id = article.id
    fixed_timestamp = datetime(2026, 4, 5, 14, 30, tzinfo=timezone.utc)

    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path))
    monkeypatch.setattr(settings, "telegram_bot_token", "token-test")

    async def broken_send(*args, **kwargs):
        _ = (args, kwargs)
        raise RuntimeError("telegram down")

    monkeypatch.setattr(service, "_send_telegram_messages", broken_send)

    result = await service.publish_approved_articles_for_package(
        session,
        package_id=package.id,
        generated_at=fixed_timestamp,
        channels=["telegram"],
    )

    assert result["published"] == 0
    assert result["files"] == 0
    assert result["failed"] == 1
    assert result["errors"][0]["channel"] == "telegram"
    assert result["errors"][0]["failure_code"] == "publish_telegram_failed"
    assert "telegram down" in result["errors"][0]["failure_message"]

    refreshed = await session.get(ProcessedArticle, article_id)
    assert refreshed is not None
    assert refreshed.status == "approved"
    assert refreshed.published_at is None
