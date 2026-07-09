from __future__ import annotations

from datetime import datetime, timezone

import pytest
from lxml import etree
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.acquisition.normalizer import normalize_html_to_text
from src.acquisition.service import fetch_full_article
from src.collectors import orchestrator
from src.core.db import Base
from src.core.models.package import Package
from src.core.models.package_source import PackageSource
from src.core.models.raw_article import RawArticle


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db_session:
        yield db_session

    await engine.dispose()


def test_normalize_html_to_text_removes_markup_and_collapses_whitespace() -> None:
    html = """
        <html>
            <body>
                <article>
                    <h1>Tieu de</h1>
                    <p>Noi dung day du</p>
                    <p>Doan thu hai</p>
                </article>
            </body>
        </html>
    """

    text = normalize_html_to_text(html)

    assert text == "Tieu de\nNoi dung day du\nDoan thu hai"


def test_normalize_html_to_text_ignores_style_and_script_blocks() -> None:
    html = """
        <html>
            <head>
                <style>
                    body { color: red; }
                </style>
                <script>
                    window.__DATA__ = "hidden";
                </script>
            </head>
            <body>
                <article>
                    <h1>Tieu de</h1>
                    <p>Noi dung day du</p>
                </article>
            </body>
        </html>
    """

    text = normalize_html_to_text(html)

    assert text == "Tieu de\nNoi dung day du"


def test_normalize_html_to_text_prefers_article_container_over_page_boilerplate() -> None:
    html = """
        <html>
            <body>
                <div class="page-shell">
                    <header>
                        <p>Site name</p>
                        <p>Navigation</p>
                    </header>
                    <main>
                        <div class="article-content">
                            <h1>Tieu de bai viet</h1>
                            <p>Doan mo dau quan trong</p>
                            <p>Doan noi dung chinh</p>
                        </div>
                    </main>
                    <footer>
                        <p>Footer link</p>
                    </footer>
                </div>
            </body>
        </html>
    """

    text = normalize_html_to_text(html)

    assert text == "Tieu de bai viet\nDoan mo dau quan trong\nDoan noi dung chinh"


@pytest.mark.parametrize(
    "html",
    [
        "<script>window.__DATA__ = 'hidden';</script>",
        "<style>body { display: none; }</style>",
    ],
)
def test_normalize_html_to_text_returns_empty_for_top_level_non_content_roots(html: str) -> None:
    text = normalize_html_to_text(html)

    assert text == ""


def test_normalize_html_to_text_fallback_strips_markup_and_boilerplate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def raise_parser_error(_candidate: str):
        raise etree.ParserError("boom")

    monkeypatch.setattr("src.acquisition.normalizer.lxml_html.fromstring", raise_parser_error)

    html = "<div><p>Keep me</p><script>window.__DATA__ = 'hidden';</script></div>"

    text = normalize_html_to_text(html)

    assert text == "Keep me"


def test_normalize_html_to_text_preserves_escaped_markup_as_literal_text() -> None:
    html = "<div>Literal &lt;strong&gt;Hello&lt;/strong&gt; text</div>"

    text = normalize_html_to_text(html)

    assert text == "Literal <strong>Hello</strong> text"


@pytest.mark.asyncio
async def test_fetch_full_article_returns_html_and_normalized_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeResponse:
        def __init__(self, url: str, text: str) -> None:
            self.url = url
            self.text = text

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            self.requested_urls: list[str] = []

        async def __aenter__(self) -> "FakeClient":
            return self

        async def __aexit__(self, exc_type, exc, tb) -> None:
            return None

        async def get(self, url: str) -> FakeResponse:
            self.requested_urls.append(url)
            return FakeResponse(
                url="https://example.com/post-1?from=redirect",
                text="<html><body><article><h1>Tieu de</h1><p>Noi dung day du</p></article></body></html>",
            )

    monkeypatch.setattr("src.acquisition.fetchers.article_fetcher.httpx.AsyncClient", FakeClient)

    item = await fetch_full_article(
        title="Tom tat ngan",
        url="https://example.com/post-1",
        source_type="rss",
    )

    assert item.title == "Tom tat ngan"
    assert item.canonical_url == "https://example.com/post-1?from=redirect"
    assert item.raw_html is not None
    assert item.raw_text == "Tieu de\nNoi dung day du"
    assert item.normalized_text == "Tieu de\nNoi dung day du"
    assert item.acquisition_method == "article_fetch"
    assert item.fetch_status == "fetched"
    assert item.normalization_status == "normalized"


@pytest.mark.asyncio
async def test_collect_for_package_fetches_full_content_before_persisting_raw(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = Package(name="Thoi su", description="Tin thoi su")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    session.add(
        PackageSource(
            package_id=package.id,
            source_type="rss",
            source_url="https://example.com/rss",
            source_name="RSS chinh",
            discovered_by_ai=False,
            is_active=True,
        )
    )
    await session.commit()

    async def fake_discovery(*_args, **_kwargs):
        return []

    async def fake_collect(_source):
        return [
            {
                "title": "Tom tat ngan",
                "url": "https://example.com/post-1",
                "raw_content": "Noi dung tom tat",
                "published_at": datetime.now(timezone.utc),
                "source": "RSS chinh",
                "source_type": "rss",
                "metadata": {"feed_title": "Example Feed"},
            }
        ]

    async def fake_fetch_full_article(**kwargs):
        assert kwargs == {
            "title": "Tom tat ngan",
            "url": "https://example.com/post-1",
            "source_type": "rss",
        }
        return orchestrator.acquisition_service.AcquisitionResult(
            title="Tom tat ngan",
            url="https://example.com/post-1",
            canonical_url="https://example.com/post-1",
            raw_html="<html><body><article><p>Noi dung day du</p></article></body></html>",
            raw_text="Noi dung day du",
            normalized_text="Noi dung day du",
            fetch_status="fetched",
            normalization_status="normalized",
            acquisition_method="article_fetch",
            source_type="rss",
            metadata={"feed_title": "Example Feed"},
        )

    monkeypatch.setattr(orchestrator, "run_discovery_flow", fake_discovery)
    monkeypatch.setattr(
        orchestrator,
        "adapter_map",
        {
            "rss": fake_collect,
        },
    )
    monkeypatch.setattr("src.acquisition.service.fetch_full_article", fake_fetch_full_article)

    collected = await orchestrator.collect_for_package(session, package.id)

    assert collected == 1

    stored_article = (await session.scalars(select(RawArticle))).one()
    assert stored_article.url == "https://example.com/post-1"
    assert stored_article.raw_html is not None
    assert stored_article.raw_content == "Noi dung day du"
    assert stored_article.normalized_text == "Noi dung day du"
    assert stored_article.acquisition_method == "article_fetch"
    assert stored_article.fetch_status == "fetched"
    assert stored_article.normalization_status == "normalized"


@pytest.mark.asyncio
async def test_collect_for_package_dedups_by_canonical_url_after_fetch(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = Package(name="Giao thong", description="Tin giao thong")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    session.add(
        PackageSource(
            package_id=package.id,
            source_type="rss",
            source_url="https://example.com/rss",
            source_name="RSS chinh",
            discovered_by_ai=False,
            is_active=True,
        )
    )
    await session.commit()

    async def fake_discovery(*_args, **_kwargs):
        return []

    async def fake_collect(_source):
        return [
            {
                "title": "Story 1",
                "url": "https://example.com/story-1?utm=feed",
                "raw_content": "Tom tat 1",
                "published_at": datetime.now(timezone.utc),
                "source": "RSS chinh",
                "source_type": "rss",
                "metadata": {"feed_title": "Example Feed"},
            },
            {
                "title": "Story 1 mirror",
                "url": "https://mirror.example/story-1",
                "raw_content": "Tom tat 1 mirror",
                "published_at": datetime.now(timezone.utc),
                "source": "RSS chinh",
                "source_type": "rss",
                "metadata": {"feed_title": "Example Feed"},
            },
        ]

    async def fake_fetch_full_article(**kwargs):
        return orchestrator.acquisition_service.AcquisitionResult(
            title=str(kwargs["title"]),
            url=str(kwargs["url"]),
            canonical_url="https://example.com/story-1",
            raw_html="<html><body><article><p>Noi dung day du</p></article></body></html>",
            raw_text="Noi dung day du",
            normalized_text="Noi dung day du",
            fetch_status="fetched",
            normalization_status="normalized",
            acquisition_method="article_fetch",
            source_type=str(kwargs["source_type"]),
        )

    monkeypatch.setattr(orchestrator, "run_discovery_flow", fake_discovery)
    monkeypatch.setattr(
        orchestrator,
        "adapter_map",
        {
            "rss": fake_collect,
        },
    )
    monkeypatch.setattr("src.acquisition.service.fetch_full_article", fake_fetch_full_article)

    collected = await orchestrator.collect_for_package(session, package.id)

    assert collected == 1

    stored_articles = (await session.scalars(select(RawArticle))).all()
    assert len(stored_articles) == 1
    assert stored_articles[0].canonical_url == "https://example.com/story-1"
    assert stored_articles[0].raw_content == "Noi dung day du"


@pytest.mark.asyncio
async def test_collect_for_package_merges_existing_row_when_canonical_matches_old_url(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = Package(name="The thao", description="Tin the thao")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    existing_article = RawArticle(
        title="Story old",
        url="https://example.com/story-1",
        raw_content="Noi dung cu",
        published_at=datetime.now(timezone.utc),
        source="RSS chinh",
        source_type="rss",
        package_ids=[package.id],
        metadata_json={},
    )
    session.add(existing_article)
    session.add(
        PackageSource(
            package_id=package.id,
            source_type="rss",
            source_url="https://example.com/rss",
            source_name="RSS chinh",
            discovered_by_ai=False,
            is_active=True,
        )
    )
    await session.commit()

    async def fake_discovery(*_args, **_kwargs):
        return []

    async def fake_collect(_source):
        return [
            {
                "title": "Story 1 canonicalized",
                "url": "https://mirror.example/story-1?utm=feed",
                "raw_content": "Tom tat 1",
                "published_at": datetime.now(timezone.utc),
                "source": "RSS chinh",
                "source_type": "rss",
                "metadata": {"feed_title": "Example Feed"},
            }
        ]

    async def fake_fetch_full_article(**kwargs):
        return orchestrator.acquisition_service.AcquisitionResult(
            title=str(kwargs["title"]),
            url=str(kwargs["url"]),
            canonical_url="https://example.com/story-1",
            raw_html="<html><body><article><p>Noi dung day du</p></article></body></html>",
            raw_text="Noi dung day du",
            normalized_text="Noi dung day du",
            fetch_status="fetched",
            normalization_status="normalized",
            acquisition_method="article_fetch",
            source_type=str(kwargs["source_type"]),
        )

    monkeypatch.setattr(orchestrator, "run_discovery_flow", fake_discovery)
    monkeypatch.setattr(orchestrator, "adapter_map", {"rss": fake_collect})
    monkeypatch.setattr("src.acquisition.service.fetch_full_article", fake_fetch_full_article)

    collected = await orchestrator.collect_for_package(session, package.id)

    assert collected == 1

    stored_articles = (await session.scalars(select(RawArticle))).all()
    assert len(stored_articles) == 1
    stored_article = stored_articles[0]
    assert stored_article.id == existing_article.id
    assert stored_article.url == "https://example.com/story-1"
    assert stored_article.canonical_url == "https://example.com/story-1"
    assert stored_article.raw_content == "Noi dung day du"
    assert stored_article.fetch_status == "fetched"


@pytest.mark.asyncio
async def test_collect_for_package_marks_fetch_failure_without_dropping_item(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = Package(name="Van hoa", description="Tin van hoa")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    session.add(
        PackageSource(
            package_id=package.id,
            source_type="rss",
            source_url="https://example.com/rss",
            source_name="RSS chinh",
            discovered_by_ai=False,
            is_active=True,
        )
    )
    await session.commit()

    async def fake_discovery(*_args, **_kwargs):
        return []

    async def fake_collect(_source):
        return [
            {
                "title": "Story failed fetch",
                "url": "https://example.com/story-failed",
                "raw_content": "Tom tat RSS",
                "published_at": datetime.now(timezone.utc),
                "source": "RSS chinh",
                "source_type": "rss",
                "metadata": {"feed_title": "Example Feed"},
            }
        ]

    async def fake_fetch_full_article(**kwargs):
        return orchestrator.acquisition_service.AcquisitionResult(
            title=str(kwargs["title"]),
            url=str(kwargs["url"]),
            canonical_url=str(kwargs["url"]),
            raw_html=None,
            raw_text="",
            normalized_text="",
            fetch_status="fetch_failed",
            normalization_status="not_attempted",
            acquisition_method="article_fetch",
            source_type=str(kwargs["source_type"]),
        )

    monkeypatch.setattr(orchestrator, "run_discovery_flow", fake_discovery)
    monkeypatch.setattr(
        orchestrator,
        "adapter_map",
        {
            "rss": fake_collect,
        },
    )
    monkeypatch.setattr("src.acquisition.service.fetch_full_article", fake_fetch_full_article)

    collected = await orchestrator.collect_for_package(session, package.id)

    assert collected == 1

    stored_article = (await session.scalars(select(RawArticle))).one()
    assert stored_article.url == "https://example.com/story-failed"
    assert stored_article.raw_content == "Tom tat RSS"
    assert stored_article.fetch_status == "fetch_failed"
    assert stored_article.normalization_status == "not_attempted"
