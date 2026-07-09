from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.core.models.user_standard import UserStandard
from src.core.models.editorial_rule import EditorialRule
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


class StubClaudeClient:
    def __init__(self, *, standards_pass: bool = True) -> None:
        self.standards_pass = standards_pass
        self.edit_calls = 0

    async def evaluate_content_filters(self, *_args, **_kwargs) -> dict[str, object]:
        return {"status": "pass", "reason": None, "matched_rules": []}

    async def summarize(self, *_args, **_kwargs) -> str:
        return "short summary"

    async def check_standards(self, *_args, **_kwargs) -> tuple[bool, str | None]:
        if self.standards_pass:
            return True, None
        return False, "Standards failed"

    async def edit(self, *_args, **_kwargs) -> str:
        self.edit_calls += 1
        return "edited article"


class RecordingClaudeClient:
    def __init__(self) -> None:
        self.summarize_content: list[str] = []
        self.edit_content: list[str] = []

    async def evaluate_content_filters(self, *_args, **_kwargs) -> dict[str, object]:
        return {"status": "pass", "reason": None, "matched_rules": []}

    async def summarize(self, *_args, **kwargs) -> str:
        self.summarize_content.append(kwargs["content"])
        return kwargs["content"]

    async def check_standards(self, *_args, **_kwargs) -> tuple[bool, str | None]:
        return True, None

    async def edit(self, *_args, **kwargs) -> str:
        self.edit_content.append(kwargs["content"])
        return f"[Bienan] {kwargs['content']}"


class CallRecordingClaudeClient:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.filter_content: list[str] = []
        self.summarize_content: list[str] = []
        self.edit_content: list[str] = []

    async def evaluate_content_filters(self, *_args, **kwargs) -> dict[str, object]:
        self.calls.append("evaluate_content_filters")
        self.filter_content.append(kwargs["content"])
        return {"status": "pass", "reason": None, "matched_rules": []}

    async def summarize(self, *_args, **kwargs) -> str:
        self.calls.append("summarize")
        self.summarize_content.append(kwargs["content"])
        return "short summary"

    async def check_standards(self, *_args, **_kwargs) -> tuple[bool, str | None]:
        self.calls.append("check_standards")
        return True, None

    async def edit(self, *_args, **kwargs) -> str:
        self.calls.append("edit")
        self.edit_content.append(kwargs["content"])
        return "edited article"


class CheckpointResumeClaudeClient:
    def __init__(self, *, standards_pass: bool = True) -> None:
        self.standards_pass = standards_pass
        self.summarize_calls = 0
        self.standards_calls = 0
        self.edit_calls = 0

    async def evaluate_content_filters(self, *_args, **_kwargs) -> dict[str, object]:
        return {"status": "pass", "reason": None, "matched_rules": []}

    async def summarize(self, *_args, **_kwargs) -> str:
        self.summarize_calls += 1
        return "fresh summary"

    async def check_standards(self, *_args, **_kwargs) -> tuple[bool, str | None]:
        self.standards_calls += 1
        if self.standards_pass:
            return True, None
        return False, "Standards failed"

    async def edit(self, *_args, **_kwargs) -> str:
        self.edit_calls += 1
        return "edited from checkpoint"


class EditorialComplianceClaudeClient:
    def __init__(self, decisions: list[dict[str, object]], edit_text: str) -> None:
        self.decisions = list(decisions)
        self.edit_text = edit_text
        self.calls: list[str] = []
        self.edit_prompts: list[str] = []

    async def evaluate_content_filters(self, *_args, **_kwargs) -> dict[str, object]:
        self.calls.append("evaluate_content_filters")
        if not self.decisions:
            raise AssertionError("No more compliance decisions configured")
        return self.decisions.pop(0)

    async def summarize(self, *_args, **_kwargs) -> str:
        self.calls.append("summarize")
        return "short summary"

    async def check_standards(self, *_args, **_kwargs) -> tuple[bool, str | None]:
        self.calls.append("check_standards")
        return True, None

    async def edit(self, *_args, **kwargs) -> str:
        self.calls.append("edit")
        self.edit_prompts.append(kwargs.get("editorial_prompt", ""))
        return self.edit_text


class OffTopicSelfReportedClaudeClient(StubClaudeClient):
    async def summarize(self, *_args, **_kwargs) -> str:
        return "Bài này thuộc lĩnh vực tài chính - ngân hàng, không liên quan đến phong thủy, tử vi hay vận mệnh."

    async def edit(self, *_args, **_kwargs) -> str:
        self.edit_calls += 1
        return "Bài này thuộc lĩnh vực tài chính - ngân hàng, không liên quan đến phong thủy, tử vi hay vận mệnh."


async def _create_package(session: AsyncSession, **kwargs) -> Package:
    package = Package(
        name=kwargs.pop("name", "Goi tin"),
        description=kwargs.pop("description", "Mo ta goi tin"),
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
        package_ids=[package_id],
        metadata_json={},
    )
    session.add(article)
    await session.commit()
    await session.refresh(article)
    return article


@pytest.mark.asyncio
async def test_process_package_rejects_when_standards_fail(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=True, minimum_priority_score=0)
    session.add(UserStandard(package_id=package.id, standard_text="Must mention official data", is_active=True))
    await session.commit()
    raw_article = await _create_raw_article(
        session,
        package.id,
        title="Rejected article",
        published_at=now - timedelta(hours=1),
    )

    result = await pipeline.process_package(session, package.id, claude_client=StubClaudeClient(standards_pass=False))

    assert result["saved"] == 1
    processed = (await session.execute(select(ProcessedArticle))).scalars().all()
    assert len(processed) == 1
    assert processed[0].raw_article_id == raw_article.id
    assert processed[0].status == "rejected"
    assert processed[0].reject_reason == "Standards failed"
    assert processed[0].standards_checked is True
    assert processed[0].standards_passed is False


@pytest.mark.asyncio
async def test_process_package_resumes_from_summary_checkpoint_without_rerunning_summary(
    session: AsyncSession,
) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    raw_article = await _create_raw_article(
        session,
        package.id,
        title="Checkpoint summary article",
        published_at=now - timedelta(minutes=30),
    )
    processing_row = ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package.id,
        summary="checkpoint summary",
        edited_content="",
        status="processing",
        processing_stage="summary_done",
        processing_started_at=now - timedelta(minutes=5),
        processing_updated_at=now - timedelta(minutes=1),
    )
    session.add(processing_row)
    await session.commit()

    client = CheckpointResumeClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert client.summarize_calls == 0
    assert client.standards_calls == 0
    assert client.edit_calls == 1
    processed = (
        await session.execute(select(ProcessedArticle).where(ProcessedArticle.raw_article_id == raw_article.id))
    ).scalars().all()
    assert len(processed) == 1
    assert processed[0].id == processing_row.id
    assert processed[0].summary == "checkpoint summary"
    assert processed[0].edited_content == "edited from checkpoint"
    assert processed[0].status == "pending_review"


@pytest.mark.asyncio
async def test_process_package_resumes_from_standards_checkpoint_without_rerunning_standards(
    session: AsyncSession,
) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=True, minimum_priority_score=0)
    session.add(UserStandard(package_id=package.id, standard_text="Keep it compliant", is_active=True))
    await session.commit()
    raw_article = await _create_raw_article(
        session,
        package.id,
        title="Checkpoint standards article",
        published_at=now - timedelta(minutes=30),
    )
    processing_row = ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package.id,
        summary="checkpoint summary",
        edited_content="",
        status="processing",
        processing_stage="standards_done",
        standards_checked=True,
        standards_passed=True,
        processing_started_at=now - timedelta(minutes=5),
        processing_updated_at=now - timedelta(minutes=1),
    )
    session.add(processing_row)
    await session.commit()

    client = CheckpointResumeClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert client.summarize_calls == 0
    assert client.standards_calls == 0
    assert client.edit_calls == 1
    processed = (
        await session.execute(select(ProcessedArticle).where(ProcessedArticle.raw_article_id == raw_article.id))
    ).scalars().all()
    assert len(processed) == 1
    assert processed[0].id == processing_row.id
    assert processed[0].summary == "checkpoint summary"
    assert processed[0].edited_content == "edited from checkpoint"
    assert processed[0].status == "pending_review"
    assert processed[0].standards_checked is True
    assert processed[0].standards_passed is True


@pytest.mark.asyncio
async def test_process_all_ready_packages_skips_paused_fields(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active_package = await _create_package(session, name="Active package", is_active=True, is_paused=False)
    paused_package = await _create_package(session, name="Paused package", is_active=True, is_paused=True)
    inactive_package = await _create_package(session, name="Inactive package", is_active=False, is_paused=False)

    processed_package_ids: list[int] = []

    async def fake_has_unprocessed_raw_articles(*_args, **_kwargs) -> bool:
        return True

    async def fake_process_package(_session: AsyncSession, package_id: int, **_kwargs) -> dict[str, int]:
        processed_package_ids.append(package_id)
        return {"package_id": package_id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}

    monkeypatch.setattr(pipeline, "_package_has_unprocessed_raw_articles", fake_has_unprocessed_raw_articles)
    monkeypatch.setattr(pipeline, "process_package", fake_process_package)

    result = await pipeline.process_all_ready_packages(session)

    assert processed_package_ids == [active_package.id]
    assert paused_package.id not in processed_package_ids
    assert inactive_package.id not in processed_package_ids
    assert result == {"packages": 1, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}


@pytest.mark.asyncio
async def test_process_all_ready_packages_still_processes_active_packages_with_pending_raw(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    active_package = await _create_package(session, name="Manual processor package", is_active=True, is_paused=False)
    processed_package_ids: list[int] = []

    async def fake_has_unprocessed_raw_articles(*_args, **_kwargs) -> bool:
        return True

    async def fake_process_package(_session: AsyncSession, package_id: int, **_kwargs) -> dict[str, int]:
        processed_package_ids.append(package_id)
        return {"package_id": package_id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}

    monkeypatch.setattr(pipeline, "_package_has_unprocessed_raw_articles", fake_has_unprocessed_raw_articles)
    monkeypatch.setattr(pipeline, "process_package", fake_process_package)

    result = await pipeline.process_all_ready_packages(session)

    assert processed_package_ids == [active_package.id]
    assert result["packages"] == 1
    assert result["processed"] == 1


@pytest.mark.asyncio
async def test_process_package_skips_standards_when_disabled(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    await _create_raw_article(
        session,
        package.id,
        title="Approved article",
        published_at=now - timedelta(hours=1),
    )

    result = await pipeline.process_package(session, package.id, claude_client=StubClaudeClient())

    assert result["saved"] == 1
    processed = (await session.execute(select(ProcessedArticle))).scalars().all()
    assert len(processed) == 1
    assert processed[0].status == "pending_review"
    assert processed[0].standards_checked is False
    assert processed[0].standards_passed is None
    assert processed[0].length_chars == len("edited article")


@pytest.mark.asyncio
async def test_process_package_prefers_normalized_text_over_raw_content(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    article = RawArticle(
        title="Normalized text article",
        url="https://example.com/normalized-text-article",
        raw_content="Raw content fallback",
        raw_text="Raw text fallback",
        normalized_text="Normalized article body",
        published_at=now - timedelta(minutes=30),
        source="manual",
        source_type="rss",
        package_ids=[package.id],
        metadata_json={},
    )
    session.add(article)
    await session.commit()

    client = CallRecordingClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert client.filter_content == ["Normalized article body"]
    assert client.summarize_content == ["Normalized article body"]
    assert client.edit_content == ["Normalized article body"]


@pytest.mark.asyncio
async def test_process_package_skips_boilerplate_dominant_content_before_ai(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    article = RawArticle(
        title="Boilerplate heavy article",
        url="https://example.com/boilerplate-heavy-article",
        raw_content="body { display: none; } html { margin: 0; padding: 0; }",
        raw_text="body { display: none; } html { margin: 0; padding: 0; }",
        normalized_text=(
            "body { display: none; } "
            "html { margin: 0; padding: 0; } "
            ".site-shell { width: 100%; height: 100%; }"
        ),
        published_at=now - timedelta(minutes=30),
        source="manual",
        source_type="rss",
        package_ids=[package.id],
        metadata_json={},
    )
    session.add(article)
    await session.commit()

    client = CallRecordingClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 1}
    assert client.calls == []
    assert client.summarize_content == []
    assert client.edit_content == []


@pytest.mark.asyncio
async def test_process_package_falls_back_from_boilerplate_normalized_text_to_raw_text(
    session: AsyncSession,
) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    article = RawArticle(
        title="Fallback article",
        url="https://example.com/fallback-article",
        raw_content="Raw content fallback",
        raw_text="Valid article body from raw text",
        normalized_text=(
            "body { display: none; } "
            "html { margin: 0; padding: 0; } "
            ".site-shell { width: 100%; height: 100%; }"
        ),
        published_at=now - timedelta(minutes=30),
        source="manual",
        source_type="rss",
        package_ids=[package.id],
        metadata_json={},
    )
    session.add(article)
    await session.commit()

    client = CallRecordingClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert client.filter_content == ["Valid article body from raw text"]
    assert client.summarize_content == ["Valid article body from raw text"]
    assert client.edit_content == ["Valid article body from raw text"]


@pytest.mark.asyncio
async def test_process_package_keeps_only_top_four_candidates(session: AsyncSession) -> None:
    package = await _create_package(
        session,
        apply_standards=False,
        keywords="alpha, beta",
        top_n_per_cycle=4,
        minimum_priority_score=0,
    )
    now = datetime.now(timezone.utc)
    for index in range(5):
        await _create_raw_article(
            session,
            package.id,
            title=f"Story {index}",
            published_at=now - timedelta(minutes=index),
        )

    result = await pipeline.process_package(session, package.id, claude_client=StubClaudeClient())

    assert result["saved"] == 4
    processed = (await session.execute(select(ProcessedArticle))).scalars().all()
    assert len(processed) == 4
    assert all(item.status == "pending_review" for item in processed)
    assert {item.raw_article_id for item in processed} == {1, 2, 3, 4}


@pytest.mark.asyncio
async def test_process_package_limits_raw_batch_to_most_recent_items(session: AsyncSession) -> None:
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    now = datetime.now(timezone.utc)
    for index in range(6):
        await _create_raw_article(
            session,
            package.id,
            title=f"Recent {index}",
            published_at=now - timedelta(minutes=index),
        )

    result = await pipeline.process_package(session, package.id, claude_client=StubClaudeClient(), raw_limit=3)

    assert result["processed"] == 3
    assert result["saved"] == 3
    processed = (await session.execute(select(ProcessedArticle).order_by(ProcessedArticle.raw_article_id))).scalars().all()
    assert [item.raw_article_id for item in processed] == [1, 2, 3]


@pytest.mark.asyncio
async def test_process_package_economy_mode_still_runs_editorial(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    await _create_raw_article(
        session,
        package.id,
        title="Economy article",
        published_at=now - timedelta(hours=1),
    )
    client = StubClaudeClient()

    result = await pipeline.process_package(
        session,
        package.id,
        claude_client=client,
        economy_mode=True,
    )

    assert result["saved"] == 1
    assert client.edit_calls == 1
    processed = (await session.execute(select(ProcessedArticle))).scalars().all()
    assert len(processed) == 1
    assert processed[0].summary == "short summary"
    assert processed[0].edited_content == "edited article"


@pytest.mark.asyncio
async def test_process_package_rejects_when_summary_or_editorial_self_reports_off_topic(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    raw_article = await _create_raw_article(
        session,
        package.id,
        title="Ngân hàng chật vật thu hồi 5.800 lượng vàng doanh nghiệp vay lúc giá 17 triệu đồng",
        published_at=now - timedelta(hours=1),
    )

    result = await pipeline.process_package(session, package.id, claude_client=OffTopicSelfReportedClaudeClient())

    assert result["saved"] == 1
    assert result["rejected"] == 1
    assert result["skipped"] == 0
    processed = (await session.execute(select(ProcessedArticle))).scalars().all()
    assert len(processed) == 1
    assert processed[0].raw_article_id == raw_article.id
    assert processed[0].status == "rejected"
    assert processed[0].reject_reason == "Generated output indicates the article is outside the field scope."


@pytest.mark.asyncio
async def test_process_package_applies_collection_window_min_score_and_top_n(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(
        session,
        apply_standards=False,
        keywords="alpha, beta",
        collection_window_hours=24,
        minimum_priority_score=80,
        top_n_per_cycle=2,
    )
    fresh_top_1 = await _create_raw_article(
        session,
        package.id,
        title="Alpha Beta fresh 1",
        published_at=now - timedelta(minutes=30),
    )
    fresh_top_2 = await _create_raw_article(
        session,
        package.id,
        title="Alpha fresh 2",
        published_at=now - timedelta(minutes=60),
    )
    await _create_raw_article(
        session,
        package.id,
        title="Plain fresh 3",
        published_at=now - timedelta(minutes=30),
    )
    await _create_raw_article(
        session,
        package.id,
        title="Beta fresh 4",
        published_at=now - timedelta(minutes=90),
    )
    await _create_raw_article(
        session,
        package.id,
        title="Alpha Beta old 5",
        published_at=now - timedelta(hours=26),
    )

    client = RecordingClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 5, "saved": 2, "rejected": 0, "skipped": 3}
    assert client.summarize_content == [
        "Content for Alpha Beta fresh 1",
        "Content for Alpha fresh 2",
    ]
    assert client.edit_content == [
        "Content for Alpha Beta fresh 1",
        "Content for Alpha fresh 2",
    ]
    processed = (await session.execute(select(ProcessedArticle).order_by(ProcessedArticle.raw_article_id))).scalars().all()
    assert [item.raw_article_id for item in processed] == [fresh_top_1.id, fresh_top_2.id]
    assert all(item.status == "pending_review" for item in processed)


@pytest.mark.asyncio
async def test_process_package_skips_recent_off_topic_article_despite_recency(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(
        session,
        name="Phong thủy – Tử vi",
        description="Nội dung về phong thủy, tử vi, vận mệnh, tuổi, cung mệnh và các thông tin tham khảo liên quan.",
        apply_standards=False,
        minimum_priority_score=70,
        top_n_per_cycle=1,
    )
    await _create_raw_article(
        session,
        package.id,
        title="Hai học sinh khai gian tuổi để thi đánh giá năng lực",
        published_at=now - timedelta(minutes=30),
    )

    client = RecordingClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client, raw_limit=1, top_limit=1)

    assert result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 1}
    assert client.summarize_content == []
    assert client.edit_content == []
    processed = (await session.execute(select(ProcessedArticle))).scalars().all()
    assert processed == []


@pytest.mark.asyncio
async def test_process_package_uses_collected_at_when_published_at_missing(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(
        session,
        apply_standards=False,
        collection_window_hours=24,
        minimum_priority_score=0,
    )
    recent_discovery = await _create_raw_article(
        session,
        package.id,
        title="Recent discovery",
        published_at=None,
        collected_at=now - timedelta(hours=1),
    )
    await _create_raw_article(
        session,
        package.id,
        title="Old discovery",
        published_at=None,
        collected_at=now - timedelta(hours=26),
    )

    client = RecordingClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 2, "saved": 1, "rejected": 0, "skipped": 1}
    assert client.summarize_content == ["Content for Recent discovery"]
    assert client.edit_content == ["Content for Recent discovery"]
    processed = (await session.execute(select(ProcessedArticle))).scalars().all()
    assert [item.raw_article_id for item in processed] == [recent_discovery.id]


@pytest.mark.asyncio
async def test_process_package_strips_html_before_ai_processing(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    article = RawArticle(
        title="HTML article",
        url="https://example.com/html-article",
        raw_content=(
            '<p>Tin <strong>nóng</strong> <a href="https://example.com">xem thêm</a>'
            '<img src="https://example.com/image.jpg"/></p>'
        ),
        published_at=now - timedelta(minutes=30),
        source="manual",
        source_type="rss",
        package_ids=[package.id],
        metadata_json={},
    )
    session.add(article)
    await session.commit()

    client = RecordingClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result["saved"] == 1
    assert client.summarize_content == ["Tin nóng xem thêm"]
    assert client.edit_content == ["Tin nóng xem thêm"]
    processed = (await session.execute(select(ProcessedArticle))).scalars().all()
    assert processed[0].summary == "Tin nóng xem thêm"
    assert processed[0].edited_content == "[Bienan] Tin nóng xem thêm"


@pytest.mark.asyncio
async def test_process_package_skips_post_edit_recheck_for_clean_articles_when_optimized(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.core.config import settings

    monkeypatch.setattr(settings, "processor_recheck_only_warnings", True)

    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Bai sach",
            url="https://example.com/bai-sach",
            raw_content="Noi dung goc",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = EditorialComplianceClaudeClient(
        [{"status": "pass", "reason": None, "matched_rules": []}],
        edit_text="edited article",
    )

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert client.calls == ["evaluate_content_filters", "summarize", "edit"]


@pytest.mark.asyncio
async def test_process_package_keeps_post_edit_recheck_for_warning_articles(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.core.config import settings

    monkeypatch.setattr(settings, "processor_recheck_only_warnings", True)

    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Bai can canh bao",
            url="https://example.com/bai-can-canh-bao-recheck",
            raw_content="Noi dung goc",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = EditorialComplianceClaudeClient(
        [
            {"status": "soft_warning", "reason": "Pre-edit warning", "matched_rules": ["Pre edit rule"]},
            {"status": "pass", "reason": None, "matched_rules": []},
        ],
        edit_text="edited article",
    )

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert client.calls == ["evaluate_content_filters", "summarize", "edit", "evaluate_content_filters"]


@pytest.mark.asyncio
async def test_process_package_rejects_when_post_edit_compliance_hard_blocks(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.core.config import settings

    monkeypatch.setattr(settings, "processor_recheck_only_warnings", False)
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    session.add(
        EditorialRule(
            package_id=package.id,
            rule_name="Van phong trung tinh",
            instruction_text="Viet trung tinh, khong giat gan",
            style_type="tone",
            sort_order=1,
            is_active=True,
        )
    )
    session.add(
        RawArticle(
            title="Bai can recheck",
            url="https://example.com/bai-can-recheck",
            raw_content="Noi dung goc",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = EditorialComplianceClaudeClient(
        [
            {"status": "pass", "reason": None, "matched_rules": []},
            {"status": "hard_block", "reason": "Noi dung sau bien tap vi pham", "matched_rules": ["Van phong trung tinh"]},
        ],
        edit_text="edited article with drift",
    )

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 1, "skipped": 0}
    assert client.calls == ["evaluate_content_filters", "summarize", "edit", "evaluate_content_filters"]
    assert client.edit_prompts[0].count("Ap dung cac rule bien tap sau:") == 1
    assert "Van phong trung tinh" in client.edit_prompts[0]

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "rejected"
    assert processed[0].reject_reason == "Noi dung sau bien tap vi pham"


@pytest.mark.asyncio
async def test_process_package_merges_post_edit_soft_warning_flags(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    session.add(
        EditorialRule(
            package_id=package.id,
            rule_name="Van phong trung tinh",
            instruction_text="Viet trung tinh, khong giat gan",
            style_type="tone",
            sort_order=1,
            is_active=True,
        )
    )
    session.add(
        RawArticle(
            title="Bai can merge warning",
            url="https://example.com/bai-can-merge-warning",
            raw_content="Noi dung goc",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = EditorialComplianceClaudeClient(
        [
            {"status": "soft_warning", "reason": "Pre-edit warning", "matched_rules": ["Pre edit rule"]},
            {"status": "soft_warning", "reason": "Post-edit warning", "matched_rules": ["Post edit rule"]},
        ],
        edit_text="edited article",
    )

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert client.calls == ["evaluate_content_filters", "summarize", "edit", "evaluate_content_filters"]

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "pending_review"
    assert processed[0].warning_flags == ["Pre edit rule", "Post edit rule"]
    assert processed[0].summary == "short summary"
    assert processed[0].edited_content == "edited article"


@pytest.mark.asyncio
async def test_status_transitions_allow_only_supported_states(session: AsyncSession) -> None:
    package = await _create_package(session, apply_standards=False)
    raw_article = await _create_raw_article(
        session,
        package.id,
        title="Transition article",
        published_at=datetime(2026, 4, 5, 12, 0, tzinfo=timezone.utc),
    )
    processed = ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package.id,
        summary="summary",
        edited_content="edited",
        status="pending_review",
        standards_checked=False,
        standards_passed=None,
        length_chars=6,
    )
    session.add(processed)
    await session.commit()
    await session.refresh(processed)

    await pipeline.transition_processed_article(session, processed.id, "approved")
    await pipeline.transition_processed_article(session, processed.id, "published")

    updated = await session.get(ProcessedArticle, processed.id)
    assert updated is not None
    assert updated.status == "published"
    assert updated.approved_at is not None
    assert updated.published_at is not None

    with pytest.raises(ValueError):
        await pipeline.transition_processed_article(session, processed.id, "draft")
