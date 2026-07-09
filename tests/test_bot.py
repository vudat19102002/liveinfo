from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.bots.handlers.commands import (
    handle_collect,
    handle_approve,
    handle_edit,
    handle_pending,
    handle_process,
    handle_reject,
    handle_publish,
    handle_test_push,
    handle_stats,
)
from src.core.db import Base
from src.core.config import settings
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle


class FakeMessage:
    def __init__(self, text: str, chat_id: int) -> None:
        self.text = text
        self.chat = SimpleNamespace(id=chat_id)
        self.bot = FakeBot()
        self.answers: list[str] = []

    async def answer(self, text: str, **_kwargs) -> None:
        self.answers.append(text)


class FakeBot:
    def __init__(self) -> None:
        self.sent_messages: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, text: str, **_kwargs) -> SimpleNamespace:
        self.sent_messages.append((chat_id, text))
        return SimpleNamespace(id=f"message-{chat_id}")


class FakeCeleryApp:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[int] | None, dict[str, object] | None]] = []

    def send_task(
        self,
        task_name: str,
        args: list[int] | None = None,
        kwargs: dict[str, object] | None = None,
    ) -> SimpleNamespace:
        self.calls.append((task_name, args, kwargs))
        return SimpleNamespace(id=f"{task_name}-task-id")


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as db_session:
        yield db_session

    await engine.dispose()


@pytest.fixture
def manual_telegram_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "telegram_aggregated_alerts_only", False)


async def _create_package(session: AsyncSession, name: str = "Goi test") -> Package:
    package = Package(name=name, description="Mo ta")
    session.add(package)
    await session.commit()
    await session.refresh(package)
    return package


async def _create_processed_article(
    session: AsyncSession,
    package_id: int,
    *,
    status: str = "pending_review",
    summary: str = "Summary text",
    edited_content: str = "Edited text",
    approved_at: datetime | None = None,
    published_at: datetime | None = None,
    reject_reason: str | None = None,
) -> ProcessedArticle:
    unique_suffix = f"{datetime.now(timezone.utc).timestamp()}-{len(summary)}-{len(edited_content)}"
    raw_article = RawArticle(
        title="Raw title",
        url=f"https://example.com/{package_id}-{status}-{unique_suffix}",
        raw_content="Raw content",
        published_at=datetime.now(timezone.utc),
        source="manual",
        source_type="rss",
        package_ids=[package_id],
        metadata_json={},
    )
    session.add(raw_article)
    await session.commit()
    await session.refresh(raw_article)

    article = ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package_id,
        summary=summary,
        edited_content=edited_content,
        status=status,
        standards_checked=False,
        standards_passed=None,
        reject_reason=reject_reason,
        length_chars=len(edited_content),
        approved_at=approved_at,
        published_at=published_at,
    )
    session.add(article)
    await session.commit()
    await session.refresh(article)
    return article


@pytest.mark.asyncio
async def test_unauthorized_users_are_denied(session: AsyncSession) -> None:
    message = FakeMessage("/pending", chat_id=999)

    await handle_pending(message, session, manager_chat_ids={1, 2})

    assert message.answers == ["Xin lỗi, bạn không có quyền sử dụng bot review."]


@pytest.mark.asyncio
async def test_collect_queues_collect_task_for_field(session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_celery = FakeCeleryApp()
    monkeypatch.setattr("src.bots.handlers.commands.celery_app", fake_celery)
    message = FakeMessage("/collect 7", chat_id=100)

    await handle_collect(message, session, manager_chat_ids={100})

    assert fake_celery.calls == [("collectors.collect_package", [7], None)]
    assert message.answers == ["Đã đưa lĩnh vực #7 vào hàng đợi collect. Task: collectors.collect_package-task-id"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("handler", "message_text"),
    [
        (handle_collect, "/collect 7"),
        (handle_process, "/process 11"),
        (handle_publish, "/publish 3"),
        (handle_test_push, "/test_push 5"),
    ],
)
async def test_ops_commands_still_respect_whitelist(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    handler,
    message_text: str,
) -> None:
    fake_celery = FakeCeleryApp()
    monkeypatch.setattr("src.bots.handlers.commands.celery_app", fake_celery)
    message = FakeMessage(message_text, chat_id=999)

    await handler(message, session, manager_chat_ids={100})

    assert fake_celery.calls == []
    assert message.answers == ["Xin lỗi, bạn không có quyền sử dụng bot review."]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("handler", "message_text", "expected_hint"),
    [
        (handle_collect, "/collect foo", "/collect <field_id>"),
        (handle_process, "/process", "/process <field_id> [economy|normal]"),
        (handle_publish, "/publish bar", "/publish <field_id>"),
    ],
)
async def test_ops_commands_return_friendly_message_for_bad_field_id(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    handler,
    message_text: str,
    expected_hint: str,
) -> None:
    fake_celery = FakeCeleryApp()
    monkeypatch.setattr("src.bots.handlers.commands.celery_app", fake_celery)
    message = FakeMessage(message_text, chat_id=100)

    await handler(message, session, manager_chat_ids={100})

    assert fake_celery.calls == []
    assert message.answers == [f"Lệnh không hợp lệ. Dùng: {expected_hint}"]


@pytest.mark.asyncio
async def test_test_push_sends_preview_to_package_test_group(session: AsyncSession) -> None:
    package = await _create_package(session)
    package.test_group_chat_id = "777"
    await session.commit()
    await session.refresh(package)
    article = await _create_processed_article(
        session,
        package.id,
        status="approved",
        summary="Summary preview",
        edited_content="Edited preview",
    )
    message = FakeMessage(f"/test_push {article.id}", chat_id=100)

    await handle_test_push(message, session, manager_chat_ids={100})

    assert message.bot.sent_messages == [
        (
            777,
            f"Test push cho lĩnh vực #{package.id} | Bài #{article.id}\n"
            f"Summary: Summary preview\n"
            f"Edited: Edited preview",
        )
    ]
    assert message.answers == ["Đã gửi preview test vào group 777."]


@pytest.mark.asyncio
async def test_test_push_requires_configured_test_group(session: AsyncSession) -> None:
    package = await _create_package(session)
    article = await _create_processed_article(
        session,
        package.id,
        status="approved",
        summary="Summary preview",
        edited_content="Edited preview",
    )
    message = FakeMessage(f"/test_push {article.id}", chat_id=100)

    await handle_test_push(message, session, manager_chat_ids={100})

    assert message.bot.sent_messages == []
    assert message.answers == ["Lĩnh vực #1 chưa cấu hình `test_group_chat_id`."]


@pytest.mark.asyncio
async def test_test_push_missing_article_is_reported_friendly(session: AsyncSession) -> None:
    message = FakeMessage("/test_push 999", chat_id=100)

    await handle_test_push(message, session, manager_chat_ids={100})

    assert message.bot.sent_messages == []
    assert message.answers == ["Không tìm thấy bài #999."]


@pytest.mark.asyncio
async def test_process_queues_process_task_for_field(session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_celery = FakeCeleryApp()
    monkeypatch.setattr("src.bots.handlers.commands.celery_app", fake_celery)
    message = FakeMessage("/process 11", chat_id=100)

    await handle_process(message, session, manager_chat_ids={100})

    assert fake_celery.calls == [("processors.process_package", [11], {"economy_mode": False})]
    assert message.answers == ["Đã đưa lĩnh vực #11 vào hàng đợi process. Task: processors.process_package-task-id"]


@pytest.mark.asyncio
async def test_process_supports_economy_mode(session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_celery = FakeCeleryApp()
    monkeypatch.setattr("src.bots.handlers.commands.celery_app", fake_celery)
    message = FakeMessage("/process 11 economy", chat_id=100)

    await handle_process(message, session, manager_chat_ids={100})

    assert fake_celery.calls == [("processors.process_package", [11], {"economy_mode": True})]
    assert message.answers == ["Đã đưa lĩnh vực #11 vào hàng đợi process economy. Task: processors.process_package-task-id"]


@pytest.mark.asyncio
async def test_publish_queues_publish_task_for_field_context(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_celery = FakeCeleryApp()
    monkeypatch.setattr("src.bots.handlers.commands.celery_app", fake_celery)
    message = FakeMessage("/publish 3", chat_id=100)

    await handle_publish(message, session, manager_chat_ids={100})

    assert fake_celery.calls == [("publishers.publish_package_approved", [3], None)]
    assert message.answers == ["Đã đưa lĩnh vực #3 vào hàng đợi publish. Task: publishers.publish_package_approved-task-id"]


@pytest.mark.asyncio
async def test_pending_lists_articles(
    session: AsyncSession,
    manual_telegram_mode: None,
) -> None:
    package = await _create_package(session)
    article = await _create_processed_article(
        session,
        package.id,
        summary="Tin nhanh",
        edited_content="Ban tin da chinh sua",
    )

    message = FakeMessage("/pending", chat_id=100)

    await handle_pending(message, session, manager_chat_ids={100})

    assert len(message.answers) == 1
    content = message.answers[0]
    assert "Các bài đang chờ duyệt:" in content
    assert f"#{article.id}" in content
    assert "Summary: Tin nhanh" in content
    assert "Edited: Ban tin da chinh sua" in content
    assert f"package_id: {package.id}" in content


@pytest.mark.asyncio
async def test_pending_splits_large_result_into_multiple_messages(
    session: AsyncSession,
    manual_telegram_mode: None,
) -> None:
    package = await _create_package(session)
    for index in range(30):
        await _create_processed_article(
            session,
            package.id,
            summary=f"Tin nhanh {index} " + ("x" * 80),
            edited_content=f"Ban tin da chinh sua {index} " + ("y" * 120),
        )

    message = FakeMessage("/pending", chat_id=100)

    await handle_pending(message, session, manager_chat_ids={100})

    assert len(message.answers) > 1
    assert message.answers[0].startswith("Các bài đang chờ duyệt:")
    assert all(len(answer) <= 4096 for answer in message.answers)


@pytest.mark.asyncio
async def test_pending_returns_aggregate_summary_in_production_mode(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = await _create_package(session)
    await _create_processed_article(session, package.id, summary="A", edited_content="B")
    await _create_processed_article(session, package.id, summary="C", edited_content="D")
    message = FakeMessage("/pending", chat_id=100)
    monkeypatch.setattr(settings, "telegram_aggregated_alerts_only", True)

    await handle_pending(message, session, manager_chat_ids={100})

    assert message.answers == ["Có 2 bài chờ duyệt trên 1 field. Vui lòng mở Web Dashboard để duyệt chi tiết."]


@pytest.mark.asyncio
async def test_approve_is_disabled_in_aggregated_alert_mode(
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    package = await _create_package(session)
    article = await _create_processed_article(session, package.id)
    message = FakeMessage(f"/approve {article.id}", chat_id=100)
    monkeypatch.setattr(settings, "telegram_aggregated_alerts_only", True)

    await handle_approve(message, session, manager_chat_ids={100})

    updated = await session.get(ProcessedArticle, article.id)
    assert updated is not None
    assert updated.status == "pending_review"
    assert message.answers == ["Chế độ production chỉ hỗ trợ duyệt chi tiết trên Web Dashboard."]


@pytest.mark.asyncio
async def test_approve_updates_status_and_timestamp(
    session: AsyncSession,
    manual_telegram_mode: None,
) -> None:
    package = await _create_package(session)
    article = await _create_processed_article(session, package.id)
    message = FakeMessage(f"/approve {article.id}", chat_id=100)

    await handle_approve(message, session, manager_chat_ids={100})

    updated = await session.get(ProcessedArticle, article.id)
    assert updated is not None
    assert updated.status == "approved"
    assert updated.approved_at is not None
    assert "Đã duyệt bài" in message.answers[0]


@pytest.mark.asyncio
async def test_reject_updates_status_and_reason(
    session: AsyncSession,
    manual_telegram_mode: None,
) -> None:
    package = await _create_package(session)
    article = await _create_processed_article(session, package.id)
    message = FakeMessage(f"/reject {article.id} Sai nội dung", chat_id=100)

    await handle_reject(message, session, manager_chat_ids={100})

    updated = await session.get(ProcessedArticle, article.id)
    assert updated is not None
    assert updated.status == "rejected"
    assert updated.reject_reason == "Sai nội dung"
    assert "Đã từ chối bài" in message.answers[0]


@pytest.mark.asyncio
async def test_edit_updates_content_and_keeps_pending_status(
    session: AsyncSession,
    manual_telegram_mode: None,
) -> None:
    package = await _create_package(session)
    article = await _create_processed_article(session, package.id)
    message = FakeMessage(f"/edit {article.id} Noi dung moi", chat_id=100)

    await handle_edit(message, session, manager_chat_ids={100})

    updated = await session.get(ProcessedArticle, article.id)
    assert updated is not None
    assert updated.edited_content == "Noi dung moi"
    assert updated.status == "pending_review"
    assert updated.approved_at is None
    assert updated.published_at is None
    assert "Đã cập nhật" in message.answers[0]


@pytest.mark.asyncio
async def test_stats_reports_counts_by_status(session: AsyncSession) -> None:
    package = await _create_package(session)
    await _create_processed_article(session, package.id, status="pending_review")
    await _create_processed_article(
        session,
        package.id,
        status="approved",
        approved_at=datetime.now(timezone.utc),
    )
    await _create_processed_article(session, package.id, status="rejected", reject_reason="Nope")
    await _create_processed_article(
        session,
        package.id,
        status="published",
        approved_at=datetime.now(timezone.utc),
        published_at=datetime.now(timezone.utc),
    )

    message = FakeMessage("/stats", chat_id=100)

    await handle_stats(message, session, manager_chat_ids={100})

    content = message.answers[0]
    assert "pending_review: 1" in content
    assert "approved: 1" in content
    assert "rejected: 1" in content
    assert "published: 1" in content


@pytest.mark.asyncio
async def test_edit_denies_published_articles(
    session: AsyncSession,
    manual_telegram_mode: None,
) -> None:
    package = await _create_package(session)
    article = await _create_processed_article(
        session,
        package.id,
        status="published",
        edited_content="Da xuat ban",
        approved_at=datetime.now(timezone.utc),
        published_at=datetime.now(timezone.utc),
    )
    message = FakeMessage(f"/edit {article.id} Noi dung moi", chat_id=100)

    await handle_edit(message, session, manager_chat_ids={100})

    updated = await session.get(ProcessedArticle, article.id)
    assert updated is not None
    assert updated.status == "published"
    assert updated.edited_content == "Da xuat ban"
    assert "không thể chỉnh sửa" in message.answers[0]
