from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.publishers.service import (
    TelegramFormatConfig,
    XMLFormatConfig,
    publish_approved_articles_for_package,
)
from src.publishes import schemas


async def list_approved_for_publish(
    session: AsyncSession,
    *,
    field_id: int | None = None,
) -> schemas.ApprovedPublishListResponse:
    query = (
        select(ProcessedArticle, RawArticle.title)
        .join(RawArticle, RawArticle.id == ProcessedArticle.raw_article_id)
        .where(
            ProcessedArticle.status == "approved",
            ProcessedArticle.published_at.is_(None),
        )
        .order_by(ProcessedArticle.package_id.asc(), ProcessedArticle.approved_at.asc().nulls_last(), ProcessedArticle.id.asc())
    )
    if field_id is not None:
        query = query.where(ProcessedArticle.package_id == field_id)

    rows = (await session.execute(query)).all()
    return schemas.ApprovedPublishListResponse(items=[_build_item(article, title) for article, title in rows])


async def run_publish_for_field(
    session: AsyncSession,
    field_id: int,
    *,
    article_ids: list[int] | None = None,
    channels: list[str] | None = None,
    xml_format: XMLFormatConfig | None = None,
    telegram_format: TelegramFormatConfig | None = None,
) -> schemas.PublishRunResponse:
    field = await session.get(Package, field_id)
    if field is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy field")

    selected_channels = [channel for channel in channels or ["xml"] if channel in {"xml", "telegram"}]
    if article_ids == []:
        raise HTTPException(status_code=400, detail="Hãy chọn ít nhất một bài đã duyệt để xuất bản.")
    if channels == []:
        raise HTTPException(status_code=400, detail="Hãy chọn ít nhất một kênh publish.")
    if "telegram" in selected_channels and not field.test_group_chat_id:
        raise HTTPException(status_code=400, detail="Field chưa cấu hình Telegram group test để publish.")

    result = await publish_approved_articles_for_package(
        session,
        field_id,
        article_ids=article_ids,
        channels=selected_channels,
        xml_format=xml_format,
        telegram_format=telegram_format,
    )
    published = result.get("published", 0)
    files = result.get("files", 0)
    failed = result.get("failed", 0)
    errors = result.get("errors", [])

    message = "Đã publish thành công"
    if failed > 0 and published == 0:
        primary_error = errors[0]["failure_message"] if errors else None
        message = str(primary_error or "Publish thất bại")
    if published == 0 and files == 0 and failed == 0:
        message = "Không có bài nào sẵn sàng để publish"

    return schemas.PublishRunResponse(
        message=message,
        field_id=field_id,
        result=schemas.PublishRunResultOut(
            published=published,
            files=files,
            failed=failed,
            errors=errors,
        ),
    )


def _build_item(article: ProcessedArticle, title: str) -> schemas.PublishItemOut:
    return schemas.PublishItemOut(
        id=article.id,
        package_id=article.package_id,
        raw_article_id=article.raw_article_id,
        title=title,
        summary=article.summary,
        edited_content=article.edited_content,
        status=article.status,
        approved_at=article.approved_at,
    )
