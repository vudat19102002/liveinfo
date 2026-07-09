from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.db import get_db_session
from src.publishes import schemas, service

router = APIRouter(prefix="/publishes", tags=["publishes"])


@router.get("/approved", response_model=schemas.ApprovedPublishListResponse)
async def list_approved_for_publish(
    field_id: int | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> schemas.ApprovedPublishListResponse:
    return await service.list_approved_for_publish(session, field_id=field_id)


@router.post("/{field_id}/run", response_model=schemas.PublishRunResponse)
async def run_publish_for_field(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.PublishRunResponse:
    return await service.run_publish_for_field(session, field_id)
