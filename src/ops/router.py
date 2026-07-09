from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.db import get_db_session
from src.ops.schemas import (
    CostSummaryResponse,
    DashboardResponse,
    FieldReadinessOverviewResponse,
    OpsActionResponse,
    QueueOverviewResponse,
)
from src.ops.service import (
    build_cost_summary,
    build_dashboard,
    build_field_readiness_overview,
    build_queue_overview,
    enqueue_process_for_field,
    enqueue_publish_for_field,
)

router = APIRouter(prefix="/ops", tags=["ops"])


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard(session: AsyncSession = Depends(get_db_session)) -> DashboardResponse:
    return await build_dashboard(session)


@router.get("/costs/summary", response_model=CostSummaryResponse)
async def get_cost_summary(session: AsyncSession = Depends(get_db_session)) -> CostSummaryResponse:
    return await build_cost_summary(session)


@router.get("/queue-overview", response_model=QueueOverviewResponse)
async def get_queue_overview(session: AsyncSession = Depends(get_db_session)) -> QueueOverviewResponse:
    return await build_queue_overview(session)


@router.get("/fields/readiness", response_model=FieldReadinessOverviewResponse)
async def get_field_readiness_overview(
    session: AsyncSession = Depends(get_db_session),
) -> FieldReadinessOverviewResponse:
    return await build_field_readiness_overview(session)


@router.post("/fields/{field_id}/process", response_model=OpsActionResponse)
async def trigger_process_for_field(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> OpsActionResponse:
    try:
        return await enqueue_process_for_field(session, field_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy field") from exc


@router.post("/fields/{field_id}/publish", response_model=OpsActionResponse)
async def trigger_publish_for_field(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> OpsActionResponse:
    try:
        return await enqueue_publish_for_field(session, field_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Không tìm thấy field") from exc
