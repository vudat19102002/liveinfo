from __future__ import annotations

from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.db import get_db_session
from src.reviews import schemas, service

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.get("/pending", response_model=schemas.PendingReviewListResponse)
async def list_pending_reviews(
    field_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> schemas.PendingReviewListResponse:
    return await service.list_pending_reviews(session, field_id=field_id)


@router.post("/{article_id}/approve", response_model=schemas.ReviewActionResponse)
async def approve_review(
    article_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.ReviewActionResponse | JSONResponse:
    try:
        return await service.approve_review(session, article_id)
    except HTTPException as exc:
        if exc.status_code == 400 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=400, content=exc.detail)
        raise


@router.post("/{article_id}/reject", response_model=schemas.ReviewActionResponse)
async def reject_review(
    article_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.ReviewActionResponse | JSONResponse:
    if request.headers.get("content-type", "").startswith("application/json"):
        payload = schemas.RejectReviewRequest.model_validate(await request.json())
        reason = payload.reason
    else:
        form_values = parse_qs((await request.body()).decode())
        reason = (form_values.get("reason") or [""])[0]

    try:
        return await service.reject_review(session, article_id, reason)
    except HTTPException as exc:
        if exc.status_code == 400 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=400, content=exc.detail)
        raise


@router.patch("/{article_id}/content", response_model=schemas.ReviewActionResponse)
async def edit_review_content(
    article_id: int,
    payload: schemas.EditReviewRequest,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.ReviewActionResponse | JSONResponse:
    try:
        return await service.edit_review_content(session, article_id, payload.edited_content)
    except HTTPException as exc:
        if exc.status_code == 400 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=400, content=exc.detail)
        raise
