from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.models.editorial_rule import EditorialRule
from src.core.models.content_filter import ContentFilter
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.processors.clients.claude import ClaudeClient
from src.policies.compiler import compile_content_filter_prompt
from src.policies.editorial import compile_editorial_prompt_for_package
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


async def _create_package(session: AsyncSession, **kwargs) -> Package:
    package = Package(name=kwargs.pop("name", "Linh vuc"), description="Mo ta linh vuc", **kwargs)
    session.add(package)
    await session.commit()
    await session.refresh(package)
    return package


class FilterAwareClaudeClient:
    def __init__(self, decision: dict[str, object]) -> None:
        self.decision = decision
        self.calls: list[str] = []

    async def evaluate_content_filters(self, *_args, **_kwargs) -> dict[str, object]:
        self.calls.append("evaluate_content_filters")
        return self.decision

    async def summarize(self, *_args, **_kwargs) -> str:  # pragma: no cover - defensive
        self.calls.append("summarize")
        raise AssertionError("summarize should not run before content filters")

    async def check_standards(self, *_args, **_kwargs) -> tuple[bool, str | None]:
        self.calls.append("check_standards")
        return True, None

    async def edit(self, *_args, **_kwargs) -> str:  # pragma: no cover - defensive
        self.calls.append("edit")
        raise AssertionError("edit should not run before content filters")


class SoftWarningClaudeClient(FilterAwareClaudeClient):
    async def summarize(self, *_args, **_kwargs) -> str:
        self.calls.append("summarize")
        return "short summary"

    async def edit(self, *_args, **_kwargs) -> str:
        self.calls.append("edit")
        return "edited article"


class SequencedClaudeClient:
    def __init__(
        self,
        *,
        filter_results: list[dict[str, object] | Exception] | None = None,
        summaries: list[str | Exception] | None = None,
        standards_results: list[tuple[bool, str | None] | Exception] | None = None,
        edits: list[str | Exception] | None = None,
    ) -> None:
        self.filter_results = list(filter_results or [{"status": "pass", "reason": None, "matched_rules": []}])
        self.summaries = list(summaries or ["short summary"])
        self.standards_results = list(standards_results or [(True, None)])
        self.edits = list(edits or ["edited article"])
        self.calls: list[str] = []

    async def evaluate_content_filters(self, *_args, **_kwargs) -> dict[str, object]:
        self.calls.append("evaluate_content_filters")
        outcome = self.filter_results.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def summarize(self, *_args, **_kwargs) -> str:
        self.calls.append("summarize")
        outcome = self.summaries.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def check_standards(self, *_args, **_kwargs) -> tuple[bool, str | None]:
        self.calls.append("check_standards")
        outcome = self.standards_results.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    async def edit(self, *_args, **_kwargs) -> str:
        self.calls.append("edit")
        outcome = self.edits.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.mark.asyncio
async def test_compile_content_filter_prompt_orders_active_rules_and_includes_context() -> None:
    package = Package(name="Thoi su", description="Tin 24h")
    rules = [
        ContentFilter(
            package=package,
            rule_name="Banh bao",
            severity="soft_warning",
            instruction_text="Gan co noi dung can xem lai",
            sort_order=2,
            is_active=True,
        ),
        ContentFilter(
            package=package,
            rule_name="Khong chong pha",
            severity="hard_block",
            instruction_text="Loai bo noi dung chong pha",
            sort_order=1,
            is_active=True,
        ),
        ContentFilter(
            package=package,
            rule_name="Rule khong active",
            severity="hard_block",
            instruction_text="Khong xuat hien",
            sort_order=0,
            is_active=False,
        ),
    ]

    prompt = compile_content_filter_prompt(package.name, package.description, rules)

    assert prompt.splitlines() == [
        "Linh vuc: Thoi su",
        "Mo ta: Tin 24h",
        "Ap dung cac rule sau:",
        "- [hard_block] Khong chong pha: Loai bo noi dung chong pha",
        "- [soft_warning] Banh bao: Gan co noi dung can xem lai",
        "Chi tra ve pass khi bai viet thuoc dung linh vuc va phu hop voi bo rule.",
        "Neu bai viet ngoai linh vuc thi phai tra ve hard_block.",
        "Neu bai viet chi trung mot vai tu mo ho trong ngu canh khac thi phai tra ve hard_block.",
        "Khong duoc pass bai viet ngoai linh vuc chi vi co the tom tat hoac bien tap no.",
        'Tra ve JSON voi status = "pass" | "hard_block" | "soft_warning" va reason.',
    ]


@pytest.mark.asyncio
async def test_process_package_hard_blocks_before_summary_and_edit(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, minimum_priority_score=0)
    session.add(
        ContentFilter(
            package_id=package.id,
            rule_name="Khong chong pha",
            severity="hard_block",
            instruction_text="Loai bo noi dung chong pha",
            sort_order=1,
            is_active=True,
        )
    )
    session.add(
        ContentFilter(
            package_id=package.id,
            rule_name="Banh bao",
            severity="soft_warning",
            instruction_text="Gan co noi dung can xem lai",
            sort_order=2,
            is_active=True,
        )
    )
    session.add(
        RawArticle(
            title="Bai can chan",
            url="https://example.com/bai-can-chan",
            raw_content="Noi dung nhay cam",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = FilterAwareClaudeClient(
        {
            "status": "hard_block",
            "reason": "Noi dung vi pham",
            "matched_rules": ["Khong chong pha"],
        }
    )

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 1, "skipped": 0}
    assert client.calls == ["evaluate_content_filters"]

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "rejected"
    assert processed[0].reject_reason == "Noi dung vi pham"


@pytest.mark.asyncio
async def test_process_package_marks_soft_warnings_on_pending_review(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, minimum_priority_score=0)
    session.add(
        ContentFilter(
            package_id=package.id,
            rule_name="Noi dung nhay cam",
            severity="soft_warning",
            instruction_text="Gan co noi dung nhay cam",
            sort_order=1,
            is_active=True,
        )
    )
    session.add(
        RawArticle(
            title="Bai can canh bao",
            url="https://example.com/bai-can-canh-bao",
            raw_content="Noi dung can canh bao",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = SoftWarningClaudeClient(
        {
            "status": "soft_warning",
            "reason": "Can review",
            "matched_rules": ["Noi dung nhay cam"],
        }
    )

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert client.calls[0] == "evaluate_content_filters"

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "pending_review"
    assert processed[0].warning_flags == ["Noi dung nhay cam"]
    assert processed[0].summary == "short summary"
    assert processed[0].edited_content == "edited article"


@pytest.mark.asyncio
async def test_claude_content_filter_prompt_uses_compiled_bundle_once() -> None:
    client = ClaudeClient(
        api_key="test-key",
        summary_model="claude-sonnet-4-6",
        editor_model="claude-sonnet-4-6",
        timeout_seconds=1,
        max_retries=0,
    )
    captured: dict[str, str] = {}

    async def fake_generate(*, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        captured["model"] = model
        captured["prompt"] = prompt
        captured["max_tokens"] = str(max_tokens)
        return '{"status":"pass","reason":null,"matched_rules":[]}'

    client._generate = fake_generate  # type: ignore[assignment]

    prompt_bundle = compile_content_filter_prompt(
        "Thoi su",
        "Tin 24h",
        [
            ContentFilter(
                package=Package(name="Thoi su", description="Tin 24h"),
                rule_name="Khong chong pha",
                severity="hard_block",
                instruction_text="Loai bo noi dung chong pha",
                sort_order=1,
                is_active=True,
            )
        ],
    )

    result = await client.evaluate_content_filters(
        prompt=prompt_bundle,
        title="Tin nong",
        content="Noi dung bai bao",
    )

    assert result == {"status": "pass", "reason": None, "matched_rules": []}


@pytest.mark.asyncio
async def test_claude_content_filter_uses_filter_model(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.core.config import settings

    monkeypatch.setattr(settings, "claude_model_filter", "claude-haiku-filter")
    monkeypatch.setattr(settings, "claude_filter_max_tokens", 111)

    client = ClaudeClient(
        api_key="test-key",
        summary_model="claude-sonnet-4-6",
        editor_model="claude-sonnet-4-6",
        timeout_seconds=1,
        max_retries=0,
    )
    captured: dict[str, str] = {}

    async def fake_generate(*, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        captured["model"] = model
        captured["prompt"] = prompt
        captured["stage"] = stage or ""
        captured["max_tokens"] = str(max_tokens)
        return '{"status":"pass","reason":null,"matched_rules":[]}'

    client._generate = fake_generate  # type: ignore[assignment]

    await client.evaluate_content_filters(
        prompt="Filter prompt",
        title="Tin nong",
        content="x" * 120,
    )

    assert captured["model"] == "claude-haiku-filter"
    assert captured["stage"] == "content_filter"
    assert captured["max_tokens"] == "111"
    assert "Article content:\n" in captured["prompt"]


@pytest.mark.asyncio
async def test_claude_summary_does_not_truncate_content() -> None:
    client = ClaudeClient(
        api_key="test-key",
        summary_model="claude-haiku-summary",
        editor_model="claude-sonnet-4-6",
        timeout_seconds=1,
        max_retries=0,
    )
    captured: dict[str, str] = {}

    async def fake_generate(*, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        captured["model"] = model
        captured["prompt"] = prompt
        captured["stage"] = stage or ""
        captured["max_tokens"] = str(max_tokens)
        return "Tom tat"

    client._generate = fake_generate  # type: ignore[assignment]

    result = await client.summarize(
        title="Tin moi",
        content="y" * 120,
        package_name="Linh vuc",
        package_description="Mo ta",
    )

    assert result == "Tom tat"
    assert captured["model"] == "claude-haiku-summary"
    assert captured["stage"] == "summary"
    assert "Article content:\n" in captured["prompt"]
    assert "y" * 120 in captured["prompt"]


@pytest.mark.asyncio
async def test_claude_editorial_prompt_uses_compiled_bundle_once() -> None:
    package = Package(name="The thao", description="Tin the thao")
    package.editorial_rules = [
        EditorialRule(
            package=package,
            rule_name="Van phong trung tinh",
            instruction_text="Viet trung tinh, khong giat gan",
            style_type="tone",
            sort_order=2,
            is_active=True,
        ),
        EditorialRule(
            package=package,
            rule_name="Uu tien ngan gon",
            instruction_text="Giu do dai ngan gon, ro rang",
            style_type="length",
            sort_order=1,
            is_active=True,
        ),
        EditorialRule(
            package=package,
            rule_name="Rule khong active",
            instruction_text="Khong su dung",
            style_type="tone",
            sort_order=0,
            is_active=False,
        ),
    ]

    prompt_bundle = compile_editorial_prompt_for_package(package)

    client = ClaudeClient(
        api_key="test-key",
        summary_model="claude-sonnet-4-6",
        editor_model="claude-sonnet-4-6",
        timeout_seconds=1,
        max_retries=0,
    )
    captured: dict[str, str] = {}

    async def fake_generate(*, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        captured["model"] = model
        captured["prompt"] = prompt
        captured["max_tokens"] = str(max_tokens)
        return "Bai da bien tap"

    client._generate = fake_generate  # type: ignore[assignment]

    result = await client.edit(
        summary="Tom tat",
        title="Tin the thao",
        content="Noi dung bai bao " * 20,
        package_name=package.name,
        package_description=package.description,
        length_requirement=180,
        editorial_prompt=prompt_bundle,
    )

    assert result == "Bai da bien tap"
    assert captured["model"] == "claude-sonnet-4-6"
    assert captured["max_tokens"] == str(client.editor_max_tokens)
    assert captured["prompt"].count("Ap dung cac rule bien tap sau:") == 1
    assert captured["prompt"].count("Uu tien ngan gon") == 1
    assert captured["prompt"].count("Van phong trung tinh") == 1
    assert "Noi dung bai bao Noi dung bai bao" in captured["prompt"]


@pytest.mark.asyncio
async def test_claude_economy_editorial_uses_tighter_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.core.config import settings

    monkeypatch.setattr(settings, "claude_economy_editor_max_tokens", 111)

    client = ClaudeClient(
        api_key="test-key",
        summary_model="claude-haiku-4-5-20251001",
        editor_model="claude-sonnet-4-6",
        timeout_seconds=1,
        max_retries=0,
    )
    captured: dict[str, str] = {}

    async def fake_generate(*, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        captured["model"] = model
        captured["prompt"] = prompt
        captured["max_tokens"] = str(max_tokens)
        captured["stage"] = stage or ""
        return "Bai economy"

    client._generate = fake_generate  # type: ignore[assignment]

    result = await client.edit(
        summary="Tom tat",
        title="Tin economy",
        content="z" * 120,
        package_name="Goi economy",
        package_description="Mo ta",
        editorial_prompt="Editorial prompt",
        economy_mode=True,
    )

    assert result == "Bai economy"
    assert captured["model"] == "claude-sonnet-4-6"
    assert captured["max_tokens"] == "111"
    assert captured["stage"] == "editorial"


@pytest.mark.asyncio
async def test_claude_content_filter_raises_normalized_provider_error_when_ai_unavailable() -> None:
    package = Package(name="Phong thủy – Tử vi", description="Noi dung tu vi")
    rules = [
        ContentFilter(
            package=package,
            rule_name="chi_giu_dung_chu_de",
            severity="hard_block",
            instruction_text="Chỉ giữ nội dung liên quan phong thủy, tử vi.",
            sort_order=1,
            is_active=True,
        )
    ]
    prompt_bundle = compile_content_filter_prompt(package.name, package.description, rules)

    client = ClaudeClient(
        api_key="test-key",
        summary_model="claude-sonnet-4-6",
        editor_model="claude-sonnet-4-6",
        timeout_seconds=1,
        max_retries=0,
    )

    async def failing_generate(*, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        raise RuntimeError("ai unavailable")

    client._generate = failing_generate  # type: ignore[assignment]

    with pytest.raises(Exception) as exc_info:
        await client.evaluate_content_filters(
            prompt=prompt_bundle,
            title="Tử vi hôm nay",
            content="Nội dung tử vi tham khảo cho ngày mới.",
            rules=rules,
        )

    error = exc_info.value
    assert type(error).__name__ == "ClaudeProviderError"
    assert getattr(error, "stage", None) == "content_filter"
    assert getattr(error, "failure_code", None) == "provider_error"
    assert getattr(error, "failure_message", None) == "ai unavailable"
    assert getattr(error, "retryable", None) is False


@pytest.mark.asyncio
async def test_process_package_marks_content_filter_failure_and_stops(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Bai loi content filter",
            url="https://example.com/bai-loi-content-filter",
            raw_content="Noi dung test",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = SequencedClaudeClient(filter_results=[RuntimeError("filter down")])

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 0}
    assert client.calls == ["evaluate_content_filters"]

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "processing"
    assert processed[0].failure_stage == "content_filter"
    assert processed[0].failure_code == "provider_error"
    assert processed[0].failure_message == "filter down"
    assert processed[0].summary == ""
    assert processed[0].edited_content == ""
    assert processed[0].retryable is False


@pytest.mark.asyncio
async def test_process_package_marks_summary_failure_and_stops(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Bai loi summary",
            url="https://example.com/bai-loi-summary",
            raw_content="Noi dung test",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = SequencedClaudeClient(summaries=[RuntimeError("summary down")])

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 0}
    assert client.calls == ["evaluate_content_filters", "summarize"]

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "processing"
    assert processed[0].failure_stage == "summary"
    assert processed[0].failure_code == "provider_error"
    assert processed[0].failure_message == "summary down"
    assert processed[0].summary == ""
    assert processed[0].edited_content == ""
    assert processed[0].retryable is False


@pytest.mark.asyncio
async def test_process_package_marks_standards_failure_and_stops(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, minimum_priority_score=0, apply_standards=True)
    session.add(
        RawArticle(
            title="Bai loi standards",
            url="https://example.com/bai-loi-standards",
            raw_content="Noi dung test",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = SequencedClaudeClient(standards_results=[RuntimeError("standards down")])

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 0}
    assert client.calls == ["evaluate_content_filters", "summarize", "check_standards"]

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "processing"
    assert processed[0].failure_stage == "standards_check"
    assert processed[0].failure_code == "provider_error"
    assert processed[0].failure_message == "standards down"
    assert processed[0].summary == "short summary"
    assert processed[0].edited_content == ""
    assert processed[0].retryable is False


@pytest.mark.asyncio
async def test_process_package_clears_failure_metadata_after_successful_retry(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Bai loi edit roi retry",
            url="https://example.com/bai-loi-edit-roi-retry",
            raw_content="Noi dung test",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    failing_client = SequencedClaudeClient(edits=[RuntimeError("edit down")])

    first_result = await pipeline.process_package(session, package.id, claude_client=failing_client)

    assert first_result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 0}

    failed_article = (await session.scalars(select(ProcessedArticle))).one()
    assert failed_article.status == "processing"
    assert failed_article.failure_stage == "edit"
    assert failed_article.failure_code == "provider_error"
    assert failed_article.failure_message == "edit down"
    assert failed_article.summary == "short summary"
    assert failed_article.edited_content == ""

    retry_client = SequencedClaudeClient()

    second_result = await pipeline.process_package(session, package.id, claude_client=retry_client)

    assert second_result == {"package_id": package.id, "processed": 1, "saved": 1, "rejected": 0, "skipped": 0}
    assert retry_client.calls == ["evaluate_content_filters", "edit"]

    retried_article = (await session.scalars(select(ProcessedArticle))).one()
    assert retried_article.id == failed_article.id
    assert retried_article.status == "pending_review"
    assert retried_article.failure_stage is None
    assert retried_article.failure_code is None
    assert retried_article.failure_message is None
    assert retried_article.failed_at is None
    assert retried_article.retryable is False
    assert retried_article.summary == "short summary"
    assert retried_article.edited_content == "edited article"


@pytest.mark.asyncio
async def test_process_package_marks_recheck_failure_with_distinct_stage(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pipeline.settings, "processor_recheck_only_warnings", False)
    now = datetime.now(timezone.utc)
    package = await _create_package(session, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Bai loi recheck",
            url="https://example.com/bai-loi-recheck",
            raw_content="Noi dung test",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = SequencedClaudeClient(
        filter_results=[
            {"status": "pass", "reason": None, "matched_rules": []},
            RuntimeError("recheck down"),
        ]
    )

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 0}
    assert client.calls == ["evaluate_content_filters", "summarize", "edit", "evaluate_content_filters"]

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "processing"
    assert processed[0].failure_stage == "recheck"
    assert processed[0].failure_code == "provider_error"
    assert processed[0].failure_message == "recheck down"
    assert processed[0].summary == "short summary"
    assert processed[0].edited_content == "edited article"


@pytest.mark.asyncio
async def test_process_package_marks_input_precheck_failure_for_truncated_source(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Bai chi co trich doan",
            url="https://example.com/bai-trich-doan",
            raw_content="Noi dung bi cat ngan...",
            raw_text="Noi dung bi cat ngan...",
            normalized_text="Noi dung bi cat ngan...",
            acquisition_method="article_fetch",
            fetch_status="fetch_failed",
            normalization_status="not_attempted",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = SequencedClaudeClient()

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 0}
    assert client.calls == []

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "processing"
    assert processed[0].failure_stage == "content_precheck"
    assert processed[0].failure_code == "incomplete_source_content"
    assert "fail-closed" in (processed[0].failure_message or "")


@pytest.mark.asyncio
async def test_process_package_marks_edit_validation_failure_when_output_equals_summary(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)
    package = await _create_package(session, minimum_priority_score=0)
    session.add(
        RawArticle(
            title="Bai edit trung summary",
            url="https://example.com/bai-edit-trung-summary",
            raw_content="Noi dung day du va hop le",
            published_at=now - timedelta(hours=1),
            source="manual",
            source_type="rss",
            package_ids=[package.id],
            metadata_json={},
        )
    )
    await session.commit()

    client = SequencedClaudeClient(
        summaries=["Tom tat hop le"],
        edits=["Tom tat hop le"],
    )

    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result == {"package_id": package.id, "processed": 1, "saved": 0, "rejected": 0, "skipped": 0}
    assert client.calls == ["evaluate_content_filters", "summarize", "edit"]

    processed = (await session.scalars(select(ProcessedArticle))).all()
    assert len(processed) == 1
    assert processed[0].status == "processing"
    assert processed[0].failure_stage == "edit_validation"
    assert processed[0].failure_code == "edited_content_equals_summary"
    assert "fail-closed" in (processed[0].failure_message or "")
