from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.celery_app import celery_app
from src.core.models.ai_usage_event import AIUsageEvent
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.fields.readiness import evaluate_field_readiness
from src.ops.schemas import (
    CostBreakdownItem,
    CostSummaryResponse,
    CostSummaryTotals,
    DashboardResponse,
    FieldReadinessOverviewItem,
    FieldReadinessOverviewResponse,
    OpsActionResponse,
    QueueOverviewItem,
    QueueOverviewResponse,
)


@dataclass(slots=True)
class _QueueCounts:
    pending_review: int = 0
    approved: int = 0
    published: int = 0
    rejected: int = 0


async def build_dashboard(session: AsyncSession) -> DashboardResponse:
    total_fields = await _count(session, select(func.count(Package.id)))
    active_fields = await _count(
        session,
        select(func.count(Package.id)).where(
            Package.is_active.is_(True),
            Package.is_paused.is_(False),
        ),
    )
    paused_fields = await _count(
        session,
        select(func.count(Package.id)).where(
            Package.is_active.is_(True),
            Package.is_paused.is_(True),
        ),
    )
    inactive_fields = await _count(session, select(func.count(Package.id)).where(Package.is_active.is_(False)))

    raw_articles_total = await _count(session, select(func.count(RawArticle.id)))
    processed_articles_total = await _count(session, select(func.count(ProcessedArticle.id)))
    pending_review = await _count(
        session,
        select(func.count(ProcessedArticle.id)).where(ProcessedArticle.status == "pending_review"),
    )
    approved = await _count(
        session,
        select(func.count(ProcessedArticle.id)).where(ProcessedArticle.status == "approved"),
    )
    published = await _count(
        session,
        select(func.count(ProcessedArticle.id)).where(ProcessedArticle.status == "published"),
    )
    rejected = await _count(
        session,
        select(func.count(ProcessedArticle.id)).where(ProcessedArticle.status == "rejected"),
    )

    cost_summary = await build_cost_summary(session)

    return DashboardResponse(
        field_counts={
            "total": total_fields,
            "active": active_fields,
            "paused": paused_fields,
            "inactive": inactive_fields,
        },
        pipeline_counts={
            "raw_articles": raw_articles_total,
            "processed_articles": processed_articles_total,
            "pending_review": pending_review,
            "approved": approved,
            "published": published,
            "rejected": rejected,
        },
        service_health={
            "database": "ok",
            "redis": "unknown",
            "celery_worker": "unknown",
        },
        ai_usage=cost_summary.totals,
    )


async def _count(session: AsyncSession, stmt) -> int:
    value = await session.scalar(stmt)
    return int(value or 0)


async def build_cost_summary(session: AsyncSession) -> CostSummaryResponse:
    totals_stmt = select(
        func.count(AIUsageEvent.id),
        func.coalesce(func.sum(AIUsageEvent.input_tokens), 0),
        func.coalesce(func.sum(AIUsageEvent.output_tokens), 0),
        func.coalesce(func.sum(AIUsageEvent.estimated_cost_usd), 0.0),
    )
    totals_row = (await session.execute(totals_stmt)).one()

    by_stage_stmt = (
        select(
            AIUsageEvent.stage,
            func.count(AIUsageEvent.id),
            func.coalesce(func.sum(AIUsageEvent.input_tokens), 0),
            func.coalesce(func.sum(AIUsageEvent.output_tokens), 0),
            func.coalesce(func.sum(AIUsageEvent.estimated_cost_usd), 0.0),
        )
        .group_by(AIUsageEvent.stage)
        .order_by(AIUsageEvent.stage.asc())
    )
    by_stage_rows = (await session.execute(by_stage_stmt)).all()

    by_field_stmt = (
        select(
            Package.id,
            Package.name,
            func.count(AIUsageEvent.id),
            func.coalesce(func.sum(AIUsageEvent.input_tokens), 0),
            func.coalesce(func.sum(AIUsageEvent.output_tokens), 0),
            func.coalesce(func.sum(AIUsageEvent.estimated_cost_usd), 0.0),
        )
        .join(AIUsageEvent, AIUsageEvent.package_id == Package.id)
        .group_by(Package.id, Package.name)
        .order_by(Package.id.asc())
    )
    by_field_rows = (await session.execute(by_field_stmt)).all()

    by_model_stmt = (
        select(
            AIUsageEvent.model,
            func.count(AIUsageEvent.id),
            func.coalesce(func.sum(AIUsageEvent.input_tokens), 0),
            func.coalesce(func.sum(AIUsageEvent.output_tokens), 0),
            func.coalesce(func.sum(AIUsageEvent.estimated_cost_usd), 0.0),
        )
        .group_by(AIUsageEvent.model)
        .order_by(AIUsageEvent.model.asc())
    )
    by_model_rows = (await session.execute(by_model_stmt)).all()

    by_provider_stmt = (
        select(
            AIUsageEvent.provider,
            func.count(AIUsageEvent.id),
            func.coalesce(func.sum(AIUsageEvent.input_tokens), 0),
            func.coalesce(func.sum(AIUsageEvent.output_tokens), 0),
            func.coalesce(func.sum(AIUsageEvent.estimated_cost_usd), 0.0),
        )
        .group_by(AIUsageEvent.provider)
        .order_by(AIUsageEvent.provider.asc())
    )
    by_provider_rows = (await session.execute(by_provider_stmt)).all()

    return CostSummaryResponse(
        totals=CostSummaryTotals(
            events=int(totals_row[0] or 0),
            input_tokens=int(totals_row[1] or 0),
            output_tokens=int(totals_row[2] or 0),
            estimated_cost_usd=round(float(totals_row[3] or 0.0), 8),
        ),
        by_stage=[
            CostBreakdownItem(
                key=str(stage),
                events=int(events or 0),
                input_tokens=int(input_tokens or 0),
                output_tokens=int(output_tokens or 0),
                estimated_cost_usd=round(float(cost or 0.0), 8),
            )
            for stage, events, input_tokens, output_tokens, cost in by_stage_rows
        ],
        by_field=[
            CostBreakdownItem(
                key=str(field_id),
                label=field_name,
                events=int(events or 0),
                input_tokens=int(input_tokens or 0),
                output_tokens=int(output_tokens or 0),
                estimated_cost_usd=round(float(cost or 0.0), 8),
            )
            for field_id, field_name, events, input_tokens, output_tokens, cost in by_field_rows
        ],
        by_model=[
            CostBreakdownItem(
                key=str(model),
                events=int(events or 0),
                input_tokens=int(input_tokens or 0),
                output_tokens=int(output_tokens or 0),
                estimated_cost_usd=round(float(cost or 0.0), 8),
            )
            for model, events, input_tokens, output_tokens, cost in by_model_rows
        ],
        by_provider=[
            CostBreakdownItem(
                key=str(provider),
                events=int(events or 0),
                input_tokens=int(input_tokens or 0),
                output_tokens=int(output_tokens or 0),
                estimated_cost_usd=round(float(cost or 0.0), 8),
            )
            for provider, events, input_tokens, output_tokens, cost in by_provider_rows
        ],
    )


async def build_queue_overview(session: AsyncSession) -> QueueOverviewResponse:
    fields = (await session.scalars(select(Package).order_by(Package.id.asc()))).all()
    rows = (
        await session.execute(
            select(ProcessedArticle.package_id, ProcessedArticle.status, func.count(ProcessedArticle.id))
            .group_by(ProcessedArticle.package_id, ProcessedArticle.status)
            .order_by(ProcessedArticle.package_id.asc(), ProcessedArticle.status.asc())
        )
    ).all()

    counts_by_field: dict[int, _QueueCounts] = {}
    for field_id, status, count in rows:
        bucket = counts_by_field.setdefault(int(field_id), _QueueCounts())
        if status == "pending_review":
            bucket.pending_review = int(count or 0)
        elif status == "approved":
            bucket.approved = int(count or 0)
        elif status == "published":
            bucket.published = int(count or 0)
        elif status == "rejected":
            bucket.rejected = int(count or 0)

    return QueueOverviewResponse(
        items=[
            QueueOverviewItem(
                field_id=field.id,
                field_name=field.name,
                pending_review=counts_by_field.get(field.id, _QueueCounts()).pending_review,
                approved=counts_by_field.get(field.id, _QueueCounts()).approved,
                published=counts_by_field.get(field.id, _QueueCounts()).published,
                rejected=counts_by_field.get(field.id, _QueueCounts()).rejected,
            )
            for field in fields
        ]
    )


async def build_field_readiness_overview(session: AsyncSession) -> FieldReadinessOverviewResponse:
    fields = (await session.scalars(select(Package).order_by(Package.id.asc()))).all()
    items: list[FieldReadinessOverviewItem] = []
    for field in fields:
        readiness = await evaluate_field_readiness(session, field.id)
        items.append(
            FieldReadinessOverviewItem(
                field_id=field.id,
                field_name=field.name,
                status=field.status,
                ready_for_activation=readiness.ready_for_activation,
                blockers_count=len(readiness.blockers),
                warnings_count=len(readiness.warnings),
            )
        )
    return FieldReadinessOverviewResponse(items=items)


async def enqueue_process_for_field(session: AsyncSession, field_id: int) -> OpsActionResponse:
    field = await session.get(Package, field_id)
    if field is None:
        raise ValueError(f"Field not found: {field_id}")
    task = celery_app.send_task("processors.process_package", args=[field_id])
    return OpsActionResponse(
        message="Đã đưa field vào hàng đợi process",
        field_id=field_id,
        task_id=task.id,
    )


async def enqueue_publish_for_field(session: AsyncSession, field_id: int) -> OpsActionResponse:
    field = await session.get(Package, field_id)
    if field is None:
        raise ValueError(f"Field not found: {field_id}")
    task = celery_app.send_task("publishers.publish_package_approved", args=[field_id])
    return OpsActionResponse(
        message="Đã đưa field vào hàng đợi publish",
        field_id=field_id,
        task_id=task.id,
    )
