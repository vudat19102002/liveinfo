from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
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


class RecordingLogger:
    def __init__(self) -> None:
        self.records: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **fields: object) -> None:
        self.records.append((event, fields))


class ResumeFromSummaryClient:
    def __init__(self) -> None:
        self.summarize_calls = 0
        self.edit_calls = 0

    async def evaluate_content_filters(self, *_args, **_kwargs) -> dict[str, object]:
        return {"status": "pass", "reason": None, "matched_rules": []}

    async def summarize(self, *_args, **_kwargs) -> str:
        self.summarize_calls += 1
        return "new summary"

    async def check_standards(self, *_args, **_kwargs) -> tuple[bool, str | None]:
        return True, None

    async def edit(self, *_args, **_kwargs) -> str:
        self.edit_calls += 1
        return "edited from checkpoint"


async def _create_package(session: AsyncSession, **kwargs) -> Package:
    package = Package(
        name=kwargs.pop("name", "Observability package"),
        description=kwargs.pop("description", "Observability description"),
        **kwargs,
    )
    session.add(package)
    await session.commit()
    await session.refresh(package)
    return package


async def _create_raw_article(
    session: AsyncSession,
    package_id: int,
    *,
    title: str,
    published_at: datetime | None,
) -> RawArticle:
    article = RawArticle(
        title=title,
        url=f"https://example.com/{title.replace(' ', '-').lower()}",
        raw_content=f"Content for {title}",
        published_at=published_at,
        source="manual",
        source_type="rss",
        package_ids=[package_id],
        metadata_json={},
    )
    session.add(article)
    await session.commit()
    await session.refresh(article)
    return article


@pytest.mark.asyncio
async def test_get_or_create_processing_record_emits_created_event(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    monkeypatch.setattr(pipeline, "logger", logger, raising=False)

    package = await _create_package(session)
    raw_article = await _create_raw_article(
        session,
        package.id,
        title="Created record article",
        published_at=datetime.now(timezone.utc) - timedelta(minutes=30),
    )

    record = await pipeline._get_or_create_processing_record(
        session,
        processing_records={},
        raw_article=raw_article,
        package_id=package.id,
    )

    assert logger.records == [
        (
            "processor.processing_record_created",
            {
                "package_id": package.id,
                "raw_article_id": raw_article.id,
                "processed_article_id": record.id,
                "processing_stage": "started",
            },
        )
    ]


@pytest.mark.asyncio
async def test_process_package_resuming_from_summary_checkpoint_emits_resume_event(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    monkeypatch.setattr(pipeline, "logger", logger, raising=False)

    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    raw_article = await _create_raw_article(
        session,
        package.id,
        title="Resume article",
        published_at=now - timedelta(minutes=30),
    )
    processing_row = ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package.id,
        summary="checkpoint summary",
        edited_content="",
        status="processing",
        standards_checked=False,
        standards_passed=None,
        warning_flags=None,
        reject_reason=None,
        length_chars=0,
        processing_stage="summary_done",
        processing_started_at=now - timedelta(minutes=10),
        processing_updated_at=now - timedelta(minutes=1),
    )
    session.add(processing_row)
    await session.commit()

    client = ResumeFromSummaryClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert client.summarize_calls == 0
    assert client.edit_calls == 1
    assert (
        "processor.resume_from_checkpoint",
        {
            "package_id": package.id,
            "raw_article_id": raw_article.id,
            "processed_article_id": processing_row.id,
            "processing_stage": "summary_done",
        },
    ) in logger.records


@pytest.mark.asyncio
async def test_checkpoint_persistence_helpers_emit_events(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    monkeypatch.setattr(pipeline, "logger", logger, raising=False)

    package = await _create_package(session)
    raw_article = await _create_raw_article(
        session,
        package.id,
        title="Checkpoint helper article",
        published_at=datetime.now(timezone.utc) - timedelta(minutes=30),
    )
    processed_article = ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package.id,
        summary="",
        edited_content="",
        status="processing",
        standards_checked=False,
        standards_passed=None,
        warning_flags=None,
        reject_reason=None,
        length_chars=0,
        processing_stage="started",
        processing_started_at=datetime.now(timezone.utc),
        processing_updated_at=datetime.now(timezone.utc),
    )
    session.add(processed_article)
    await session.commit()

    await pipeline._persist_summary_checkpoint(session, processed_article, summary="saved summary")
    await pipeline._persist_standards_checkpoint(
        session,
        processed_article,
        standards_checked=True,
        standards_passed=True,
    )
    await pipeline._persist_edit_checkpoint(session, processed_article, edited_content="saved edit body")

    assert logger.records == [
        (
            "processor.summary_checkpoint_saved",
            {
                "package_id": package.id,
                "raw_article_id": raw_article.id,
                "processed_article_id": processed_article.id,
                "processing_stage": "summary_done",
            },
        ),
        (
            "processor.standards_checkpoint_saved",
            {
                "package_id": package.id,
                "raw_article_id": raw_article.id,
                "processed_article_id": processed_article.id,
                "processing_stage": "standards_done",
                "standards_checked": True,
                "standards_passed": True,
            },
        ),
        (
            "processor.edit_checkpoint_saved",
            {
                "package_id": package.id,
                "raw_article_id": raw_article.id,
                "processed_article_id": processed_article.id,
                "processing_stage": "edit_done",
                "length_chars": len("saved edit body"),
            },
        ),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "reject_reason"),
    [
        ("pending_review", None),
        ("rejected", "Filtered out"),
    ],
)
async def test_finalize_processing_record_emits_finalized_event_for_terminal_statuses(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    status: str,
    reject_reason: str | None,
) -> None:
    logger = RecordingLogger()
    monkeypatch.setattr(pipeline, "logger", logger, raising=False)

    package = await _create_package(session)
    raw_article = await _create_raw_article(
        session,
        package.id,
        title=f"Finalize {status} article",
        published_at=datetime.now(timezone.utc) - timedelta(minutes=30),
    )
    processed_article = ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package.id,
        summary="existing summary",
        edited_content="existing edit",
        status="processing",
        standards_checked=False,
        standards_passed=None,
        warning_flags=None,
        reject_reason=None,
        length_chars=len("existing edit"),
        processing_stage="edit_done",
        processing_started_at=datetime.now(timezone.utc),
        processing_updated_at=datetime.now(timezone.utc),
    )
    session.add(processed_article)
    await session.commit()

    await pipeline._finalize_processing_record(
        session,
        processed_article,
        summary="final summary",
        edited_content="final content",
        status=status,
        standards_checked=(status == "pending_review"),
        standards_passed=(True if status == "pending_review" else None),
        warning_flags=["soft-warning"] if status == "pending_review" else None,
        reject_reason=reject_reason,
    )

    assert logger.records == [
        (
            "processor.processing_finalized",
            {
                "package_id": package.id,
                "raw_article_id": raw_article.id,
                "processed_article_id": processed_article.id,
                "status": status,
                "processing_stage": "finalized",
            },
        )
    ]
