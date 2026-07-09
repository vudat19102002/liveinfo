from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class PublishItemOut(BaseModel):
    id: int
    package_id: int
    raw_article_id: int
    title: str
    summary: str
    edited_content: str
    status: str
    approved_at: datetime | None = None


class ApprovedPublishListResponse(BaseModel):
    items: list[PublishItemOut]


class PublishRunResultOut(BaseModel):
    published: int
    files: int
    failed: int
    errors: list[dict[str, str | int]] = []


class PublishRunResponse(BaseModel):
    message: str
    field_id: int
    result: PublishRunResultOut
