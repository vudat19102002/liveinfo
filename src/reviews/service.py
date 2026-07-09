from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.reviews import schemas

PENDING_STATUS = "pending_review"
TERMINAL_STATUSES = {"approved", "rejected", "published"}


async def list_pending_reviews(session: AsyncSession, *, field_id: int | None = None) -> schemas.PendingReviewListResponse:
    query = (
        select(ProcessedArticle, RawArticle.title)
        .join(RawArticle, RawArticle.id == ProcessedArticle.raw_article_id)
        .where(ProcessedArticle.status == PENDING_STATUS, ProcessedArticle.failure_stage.is_(None))
        .order_by(ProcessedArticle.package_id.asc(), ProcessedArticle.id.asc())
    )
    if field_id is not None:
        query = query.where(ProcessedArticle.package_id == field_id)

    rows = (await session.execute(query)).all()
    return schemas.PendingReviewListResponse(items=[_build_item(article, title) for article, title in rows])


async def approve_review(session: AsyncSession, article_id: int) -> schemas.ReviewActionResponse:
    article, title = await _load_article_with_title(session, article_id)
    _ensure_article_review_ready(article, action_label="duyệt")

    article.status = "approved"
    article.approved_at = datetime.now(timezone.utc)
    article.reject_reason = None
    await session.commit()
    await session.refresh(article)
    return schemas.ReviewActionResponse(message="Đã duyệt bài", article=_build_item(article, title))


async def reject_review(session: AsyncSession, article_id: int, reason: str) -> schemas.ReviewActionResponse:
    article, title = await _load_article_with_title(session, article_id)
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise HTTPException(status_code=400, detail={"message": "Lý do từ chối là bắt buộc"})
    _ensure_article_review_ready(article, action_label="từ chối")

    article.status = "rejected"
    article.reject_reason = normalized_reason
    await session.commit()
    await session.refresh(article)
    return schemas.ReviewActionResponse(message="Đã từ chối bài", article=_build_item(article, title))


async def edit_review_content(session: AsyncSession, article_id: int, edited_content: str) -> schemas.ReviewActionResponse:
    article, title = await _load_article_with_title(session, article_id)
    normalized_content = edited_content.strip()
    if not normalized_content:
        raise HTTPException(status_code=400, detail={"message": "Nội dung chỉnh sửa không được để trống"})
    if article.status == "published":
        raise HTTPException(status_code=400, detail={"message": "Bài đã xuất bản, không thể chỉnh sửa"})
    if article.failure_stage:
        raise HTTPException(status_code=400, detail={"message": "Bài chưa hoàn tất xử lý AI, không thể chỉnh sửa"})

    article.edited_content = normalized_content
    if article.status not in TERMINAL_STATUSES:
        article.status = PENDING_STATUS
    await session.commit()
    await session.refresh(article)
    return schemas.ReviewActionResponse(message="Đã cập nhật nội dung bài", article=_build_item(article, title))


async def _load_article_with_title(session: AsyncSession, article_id: int) -> tuple[ProcessedArticle, str]:
    row = await session.execute(
        select(ProcessedArticle, RawArticle.title)
        .join(RawArticle, RawArticle.id == ProcessedArticle.raw_article_id)
        .where(ProcessedArticle.id == article_id)
    )
    result = row.first()
    if result is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài")
    article, title = result
    return article, title


def _build_item(article: ProcessedArticle, title: str) -> schemas.ReviewItemOut:
    return schemas.ReviewItemOut(
        id=article.id,
        package_id=article.package_id,
        raw_article_id=article.raw_article_id,
        title=title,
        summary=article.summary,
        edited_content=article.edited_content,
        status=article.status,
        reject_reason=article.reject_reason,
        approved_at=article.approved_at,
    )


def _ensure_article_review_ready(article: ProcessedArticle, *, action_label: str) -> None:
    if article.status != PENDING_STATUS:
        raise HTTPException(status_code=400, detail={"message": "Bài hiện không ở trạng thái chờ duyệt"})
    if article.failure_stage:
        raise HTTPException(
            status_code=400,
            detail={"message": f"Bài chưa hoàn tất xử lý AI, không thể {action_label}"},
        )
