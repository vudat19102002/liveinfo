from __future__ import annotations

from pydantic import BaseModel


class CostBreakdownItem(BaseModel):
    key: str
    events: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float
    label: str | None = None


class CostSummaryTotals(BaseModel):
    events: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float


class DashboardResponse(BaseModel):
    field_counts: dict[str, int]
    pipeline_counts: dict[str, int]
    service_health: dict[str, str]
    ai_usage: CostSummaryTotals


class CostSummaryResponse(BaseModel):
    totals: CostSummaryTotals
    by_stage: list[CostBreakdownItem]
    by_field: list[CostBreakdownItem]
    by_model: list[CostBreakdownItem]
    by_provider: list[CostBreakdownItem]


class QueueOverviewItem(BaseModel):
    field_id: int
    field_name: str
    pending_review: int
    approved: int
    published: int
    rejected: int


class QueueOverviewResponse(BaseModel):
    items: list[QueueOverviewItem]


class FieldReadinessOverviewItem(BaseModel):
    field_id: int
    field_name: str
    status: str
    ready_for_activation: bool
    blockers_count: int
    warnings_count: int


class FieldReadinessOverviewResponse(BaseModel):
    items: list[FieldReadinessOverviewItem]


class OpsActionResponse(BaseModel):
    message: str
    field_id: int
    task_id: str
