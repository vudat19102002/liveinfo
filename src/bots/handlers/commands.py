from __future__ import annotations

from datetime import datetime, timezone
from textwrap import shorten

from aiogram.types import Message
from fastapi import HTTPException
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.celery_app import celery_app
from src.core.config import settings
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle

logger = structlog.get_logger(__name__)

PENDING_STATUS = "pending_review"
TERMINAL_STATUSES = {"approved", "rejected", "published"}
TELEGRAM_MESSAGE_LIMIT = 4000


def parse_manager_chat_ids(raw_ids: str) -> set[int]:
    chat_ids: set[int] = set()
    for item in raw_ids.split(","):
        value = item.strip()
        if not value:
            continue
        try:
            chat_ids.add(int(value))
        except ValueError:
            continue
    return chat_ids


def _is_authorized(message: Message, manager_chat_ids: set[int]) -> bool:
    chat_id = message.chat.id if message.chat else None
    return chat_id in manager_chat_ids


async def _deny_if_unauthorized(message: Message, manager_chat_ids: set[int]) -> bool:
    if _is_authorized(message, manager_chat_ids):
        return False
    logger.warning(
        "telegram.unauthorized",
        chat_id=message.chat.id if message.chat else None,
        allowed_chat_ids=sorted(manager_chat_ids),
        text=message.text,
    )
    await message.answer("Xin lỗi, bạn không có quyền sử dụng bot review.")
    return True


def _preview(value: str | None, limit: int = 140) -> str:
    text = (value or "").strip()
    return text if len(text) <= limit else shorten(text, width=limit, placeholder="...")


def _format_optional_int(value: int | None) -> str:
    return str(value) if value is not None else "—"


def _chunk_lines(lines: list[str], *, limit: int = TELEGRAM_MESSAGE_LIMIT) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []

    for line in lines:
        candidate = "\n".join([*current, line]) if current else line
        if current and len(candidate) > limit:
            chunks.append("\n".join(current))
            current = [line]
            continue
        current.append(line)

    if current:
        chunks.append("\n".join(current))
    return chunks


async def pending_command(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    if await _deny_if_unauthorized(message, manager_chat_ids):
        return

    logger.info("telegram.pending.fetching")
    articles = (
        await session.scalars(
            select(ProcessedArticle)
            .where(ProcessedArticle.status == PENDING_STATUS)
            .order_by(ProcessedArticle.id.asc())
        )
    ).all()

    if not articles:
        logger.info("telegram.pending.empty")
        await message.answer("Không có bài nào đang chờ duyệt.")
        return

    if settings.telegram_aggregated_alerts_only:
        package_ids = {article.package_id for article in articles if article.package_id is not None}
        await message.answer(
            f"Có {len(articles)} bài chờ duyệt trên {len(package_ids)} field. "
            "Vui lòng mở Web Dashboard để duyệt chi tiết."
        )
        logger.info("telegram.pending.aggregate_sent", count=len(articles), fields=len(package_ids))
        return

    lines = ["Các bài đang chờ duyệt:"]
    for article in articles:
        lines.append(f"#{article.id} | package_id: {_format_optional_int(article.package_id)}")
        lines.append(f"Summary: {_preview(article.summary)}")
        lines.append(f"Edited: {_preview(article.edited_content)}")
    for chunk in _chunk_lines(lines):
        await message.answer(chunk)
    logger.info("telegram.pending.sent", count=len(articles))


async def approve_command(
    message: Message,
    session: AsyncSession,
    manager_chat_ids: set[int],
    article_id: int,
) -> None:
    if await _deny_if_unauthorized(message, manager_chat_ids):
        return
    if settings.telegram_aggregated_alerts_only:
        await message.answer("Chế độ production chỉ hỗ trợ duyệt chi tiết trên Web Dashboard.")
        return

    article = await session.get(ProcessedArticle, article_id)
    if article is None:
        logger.info("telegram.approve.not_found", article_id=article_id)
        await message.answer(f"Không tìm thấy bài #{article_id}.")
        return
    if article.status != PENDING_STATUS:
        logger.info("telegram.approve.invalid_status", article_id=article_id, status=article.status)
        await message.answer(f"Bài #{article_id} hiện không ở trạng thái chờ duyệt.")
        return

    article.status = "approved"
    article.approved_at = datetime.now(timezone.utc)
    article.reject_reason = None
    await session.commit()
    await session.refresh(article)
    logger.info("telegram.approve.done", article_id=article_id)
    await message.answer(f"Đã duyệt bài #{article_id}.")


async def reject_command(
    message: Message,
    session: AsyncSession,
    manager_chat_ids: set[int],
    article_id: int,
    reason: str,
) -> None:
    if await _deny_if_unauthorized(message, manager_chat_ids):
        return
    if settings.telegram_aggregated_alerts_only:
        await message.answer("Chế độ production chỉ hỗ trợ từ chối chi tiết trên Web Dashboard.")
        return

    article = await session.get(ProcessedArticle, article_id)
    if article is None:
        logger.info("telegram.reject.not_found", article_id=article_id)
        await message.answer(f"Không tìm thấy bài #{article_id}.")
        return
    if article.status != PENDING_STATUS:
        logger.info("telegram.reject.invalid_status", article_id=article_id, status=article.status)
        await message.answer(f"Bài #{article_id} hiện không ở trạng thái chờ duyệt.")
        return

    article.status = "rejected"
    article.reject_reason = reason.strip()
    await session.commit()
    await session.refresh(article)
    logger.info("telegram.reject.done", article_id=article_id)
    await message.answer(f"Đã từ chối bài #{article_id}.")


async def edit_command(
    message: Message,
    session: AsyncSession,
    manager_chat_ids: set[int],
    article_id: int,
    text: str,
) -> None:
    if await _deny_if_unauthorized(message, manager_chat_ids):
        return
    if settings.telegram_aggregated_alerts_only:
        await message.answer("Chế độ production chỉ hỗ trợ chỉnh sửa chi tiết trên Web Dashboard.")
        return

    article = await session.get(ProcessedArticle, article_id)
    if article is None:
        logger.info("telegram.edit.not_found", article_id=article_id)
        await message.answer(f"Không tìm thấy bài #{article_id}.")
        return
    if article.status == "published":
        logger.info("telegram.edit.published_denied", article_id=article_id)
        await message.answer(f"Bài #{article_id} đã xuất bản, không thể chỉnh sửa.")
        return

    article.edited_content = text.strip()
    if article.status not in TERMINAL_STATUSES:
        article.status = PENDING_STATUS
    await session.commit()
    await session.refresh(article)
    logger.info("telegram.edit.done", article_id=article_id)
    await message.answer(f"Đã cập nhật nội dung bài #{article_id}.")


async def stats_command(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    if await _deny_if_unauthorized(message, manager_chat_ids):
        return

    logger.info("telegram.stats.fetching")
    rows = await session.execute(
        select(ProcessedArticle.status, func.count(ProcessedArticle.id)).group_by(ProcessedArticle.status)
    )
    counts = {status: count for status, count in rows.all()}
    lines = ["Thống kê bài viết:"]
    for status in ("pending_review", "approved", "rejected", "published"):
        lines.append(f"{status}: {counts.get(status, 0)}")
    await message.answer("\n".join(lines))
    logger.info("telegram.stats.sent", counts=counts)


def _split_command_args(message: Message) -> list[str]:
    text = (message.text or "").strip()
    parts = text.split(maxsplit=1)
    return parts[1].split(maxsplit=1) if len(parts) > 1 else []


def parse_field_id(message: Message) -> int:
    parts = _split_command_args(message)
    if not parts:
        raise HTTPException(status_code=400, detail="field id is required")
    try:
        return int(parts[0])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid field id") from exc


def parse_process_options(message: Message) -> tuple[int, bool]:
    parts = _split_command_args(message)
    if not parts:
        raise HTTPException(status_code=400, detail="field id is required")
    try:
        field_id = int(parts[0])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid field id") from exc

    mode = parts[1].strip().lower() if len(parts) > 1 else "normal"
    if mode not in {"normal", "economy"}:
        raise HTTPException(status_code=400, detail="invalid process mode")
    return field_id, mode == "economy"


def parse_article_id_and_text(message: Message, minimum_parts: int = 1) -> tuple[int, str]:
    parts = _split_command_args(message)
    if len(parts) < minimum_parts:
        raise HTTPException(status_code=400, detail="invalid command arguments")
    try:
        article_id = int(parts[0])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid article id") from exc
    text = parts[1] if len(parts) > 1 else ""
    return article_id, text


async def _handle_bad_field_id(message: Message, command_name: str) -> None:
    await message.answer(f"Lệnh không hợp lệ. Dùng: /{command_name} <field_id>")


async def _handle_bad_process_command(message: Message) -> None:
    await message.answer("Lệnh không hợp lệ. Dùng: /process <field_id> [economy|normal]")


async def _enqueue_task_and_respond(
    message: Message,
    *,
    task_name: str,
    field_id: int | None,
    action_text: str,
    include_field_in_response: bool = True,
    task_args: list[int] | None = None,
    task_kwargs: dict[str, object] | None = None,
) -> None:
    task = celery_app.send_task(task_name, args=task_args, kwargs=task_kwargs)
    if include_field_in_response and field_id is not None:
        await message.answer(f"Đã đưa lĩnh vực #{field_id} vào hàng đợi {action_text}. Task: {task.id}")
    else:
        await message.answer(f"Đã đưa vào hàng đợi {action_text}. Task: {task.id}")


async def handle_pending(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    await pending_command(message, session, manager_chat_ids)


async def handle_approve(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    try:
        article_id, _ = parse_article_id_and_text(message)
    except HTTPException:
        await message.answer("Lệnh không hợp lệ. Dùng: /approve <article_id>")
        return
    await approve_command(message, session, manager_chat_ids, article_id)


async def handle_reject(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    try:
        article_id, reason = parse_article_id_and_text(message, minimum_parts=2)
    except HTTPException:
        await message.answer("Lệnh không hợp lệ. Dùng: /reject <article_id> <lý do>")
        return
    reason = reason.strip()
    if not reason:
        await message.answer("Vui lòng nhập lý do loại bài. Dùng: /reject <article_id> <lý do>")
        return
    await reject_command(message, session, manager_chat_ids, article_id, reason)


async def handle_edit(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    try:
        article_id, text = parse_article_id_and_text(message, minimum_parts=2)
    except HTTPException:
        await message.answer("Lệnh không hợp lệ. Dùng: /edit <article_id> <nội dung>")
        return
    text = text.strip()
    if not text:
        await message.answer("Vui lòng nhập nội dung biên tập. Dùng: /edit <article_id> <nội dung>")
        return
    await edit_command(message, session, manager_chat_ids, article_id, text)


async def handle_stats(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    await stats_command(message, session, manager_chat_ids)


async def handle_collect(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    if await _deny_if_unauthorized(message, manager_chat_ids):
        return
    try:
        field_id = parse_field_id(message)
    except HTTPException:
        await _handle_bad_field_id(message, "collect")
        return
    logger.info("telegram.collect.requested", chat_id=message.chat.id if message.chat else None, field_id=field_id)
    await _enqueue_task_and_respond(
        message,
        task_name="collectors.collect_package",
        field_id=field_id,
        action_text="collect",
        task_args=[field_id],
    )


async def handle_process(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    if await _deny_if_unauthorized(message, manager_chat_ids):
        return
    try:
        field_id, economy_mode = parse_process_options(message)
    except HTTPException:
        await _handle_bad_process_command(message)
        return
    logger.info(
        "telegram.process.requested",
        chat_id=message.chat.id if message.chat else None,
        field_id=field_id,
        economy_mode=economy_mode,
    )
    await _enqueue_task_and_respond(
        message,
        task_name="processors.process_package",
        field_id=field_id,
        action_text="process economy" if economy_mode else "process",
        task_args=[field_id],
        task_kwargs={"economy_mode": economy_mode},
    )


async def handle_publish(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    if await _deny_if_unauthorized(message, manager_chat_ids):
        return
    try:
        field_id = parse_field_id(message)
    except HTTPException:
        await _handle_bad_field_id(message, "publish")
        return
    logger.info("telegram.publish.requested", chat_id=message.chat.id if message.chat else None, field_id=field_id)
    await _enqueue_task_and_respond(
        message,
        task_name="publishers.publish_package_approved",
        field_id=field_id,
        action_text="publish",
        task_args=[field_id],
    )


async def handle_test_push(message: Message, session: AsyncSession, manager_chat_ids: set[int]) -> None:
    if await _deny_if_unauthorized(message, manager_chat_ids):
        return

    try:
        article_id, _ = parse_article_id_and_text(message)
    except HTTPException:
        await message.answer("Lệnh không hợp lệ. Dùng: /test_push <article_id>")
        return

    article = await session.get(ProcessedArticle, article_id)
    if article is None:
        await message.answer(f"Không tìm thấy bài #{article_id}.")
        return

    package = await session.get(Package, article.package_id)
    if package is None:
        await message.answer(f"Không tìm thấy lĩnh vực #{article.package_id} của bài #{article_id}.")
        return

    if not package.test_group_chat_id:
        await message.answer(f"Lĩnh vực #{package.id} chưa cấu hình `test_group_chat_id`.")
        return

    try:
        test_chat_id = int(package.test_group_chat_id)
    except ValueError:
        await message.answer(f"Giá trị `test_group_chat_id` của lĩnh vực #{package.id} không hợp lệ.")
        return

    preview_text = (
        f"Test push cho lĩnh vực #{package.id} | Bài #{article.id}\n"
        f"Summary: {article.summary}\n"
        f"Edited: {article.edited_content}"
    )
    await message.bot.send_message(test_chat_id, preview_text)
    await message.answer(f"Đã gửi preview test vào group {test_chat_id}.")


__all__ = [
    "PENDING_STATUS",
    "TERMINAL_STATUSES",
    "approve_command",
    "edit_command",
    "handle_collect",
    "handle_approve",
    "handle_edit",
    "handle_pending",
    "handle_process",
    "handle_reject",
    "handle_publish",
    "handle_test_push",
    "handle_stats",
    "parse_article_id_and_text",
    "parse_field_id",
    "parse_process_options",
    "parse_manager_chat_ids",
    "pending_command",
    "reject_command",
    "stats_command",
]
