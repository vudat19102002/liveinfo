from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.processors import pipeline


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db_session:
        yield db_session

    await engine.dispose()


async def _create_package(session: AsyncSession, *, name: str) -> Package:
    package = Package(name=name, description=f"{name} description")
    session.add(package)
    await session.commit()
    await session.refresh(package)
    return package


async def _create_raw_article(
    session: AsyncSession,
    *,
    title: str,
    package_ids: list[int],
    published_at: datetime | None,
    collected_at: datetime | None = None,
) -> RawArticle:
    article = RawArticle(
        title=title,
        url=f"https://example.com/{title.replace(' ', '-').lower()}",
        raw_content=f"Content for {title}",
        published_at=published_at,
        collected_at=collected_at,
        source="manual",
        source_type="rss",
        package_ids=package_ids,
        metadata_json={},
    )
    session.add(article)
    await session.commit()
    await session.refresh(article)
    return article


@contextmanager
def capture_sql(engine) -> list[str]:
    statements: list[str] = []

    def before_cursor_execute(
        _conn,
        _cursor,
        statement,
        _parameters,
        _context,
        _executemany,
    ) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", before_cursor_execute)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", before_cursor_execute)


@pytest.mark.asyncio
async def test_load_pending_raw_articles_filters_by_package_and_excludes_processed_rows(
    session: AsyncSession,
) -> None:
    engine = session.get_bind()
    assert engine is not None

    package = await _create_package(session, name="Package A")
    other_package = await _create_package(session, name="Package B")
    now = datetime.now(timezone.utc)

    keep = await _create_raw_article(
        session,
        title="keep",
        package_ids=[package.id],
        published_at=now,
    )
    processed = await _create_raw_article(
        session,
        title="processed",
        package_ids=[package.id],
        published_at=now - timedelta(minutes=1),
    )
    await _create_raw_article(
        session,
        title="other",
        package_ids=[other_package.id],
        published_at=now - timedelta(minutes=2),
    )
    session.add(
        ProcessedArticle(
            raw_article_id=processed.id,
            package_id=package.id,
            summary="done",
            edited_content="done",
            status="pending_review",
            standards_checked=False,
            standards_passed=None,
        )
    )
    await session.commit()

    with capture_sql(engine) as statements:
        rows = await pipeline._load_pending_raw_articles(session, package.id)

    assert [row.id for row in rows] == [keep.id]
    sql = "\n".join(statements)
    assert "FROM raw_articles" in sql
    assert "package_ids" in sql
    assert "WHERE" in sql and "package_ids" in sql
    assert "NOT EXISTS" in sql or "EXISTS" in sql
    assert "processed_articles" in sql


@pytest.mark.asyncio
async def test_load_pending_raw_articles_orders_by_effective_timestamp_and_respects_limit(
    session: AsyncSession,
) -> None:
    engine = session.get_bind()
    assert engine is not None

    package = await _create_package(session, name="Package C")
    now = datetime.now(timezone.utc)
    newest = await _create_raw_article(
        session,
        title="newest",
        package_ids=[package.id],
        published_at=None,
        collected_at=now,
    )
    middle = await _create_raw_article(
        session,
        title="middle",
        package_ids=[package.id],
        published_at=now - timedelta(minutes=1),
    )
    await _create_raw_article(
        session,
        title="oldest",
        package_ids=[package.id],
        published_at=now - timedelta(minutes=2),
    )

    with capture_sql(engine) as statements:
        rows = await pipeline._load_pending_raw_articles(session, package.id, limit=2)

    assert [row.id for row in rows] == [newest.id, middle.id]
    sql = "\n".join(statements)
    assert "ORDER BY" in sql
    assert "published_at" in sql or "collected_at" in sql
    assert "LIMIT" in sql
