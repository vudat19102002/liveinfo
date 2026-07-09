from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ReviewItemOut(BaseModel):
    id: int
    package_id: int
    raw_article_id: int
    title: str
    summary: str
    edited_content: str
    status: str
    reject_reason: str | None = None
    approved_at: datetime | None = None


class PendingReviewListResponse(BaseModel):
    items: list[ReviewItemOut]


class ReviewActionResponse(BaseModel):
    message: str
    article: ReviewItemOut


class RejectReviewRequest(BaseModel):
    reason: str = Field(..., min_length=1)


class EditReviewRequest(BaseModel):
    edited_content: str = Field(..., min_length=1)
