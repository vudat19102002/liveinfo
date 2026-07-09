from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from urllib.parse import parse_qs
import structlog

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.db import get_db_session
from src.core.models.field_source import FieldSource
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.priority_rule import PriorityRule
from src.core.models.raw_article import RawArticle
from src.core.models.schedule_slot import ScheduleSlot
from src.fields import schemas as field_schemas
from src.fields import service as field_service
from src.ops.service import build_cost_summary, build_dashboard, build_field_readiness_overview, build_queue_overview
from src.policies import schemas as policy_schemas
from src.policies import service as policy_service
from src.settings import service as settings_service
from src.settings.service import CATEGORY_LABELS
from src.processors.selector import score_candidate
from src.publishes import service as publish_service
from src.reviews import service as review_service

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
router = APIRouter(prefix="/ui", tags=["ui"])
logger = structlog.get_logger(__name__)

FIELD_NAME_MAX_LENGTH = 255
FIELD_DESCRIPTION_MAX_LENGTH = 500


NAV_ITEMS = [
    {"label": "Tổng quan (Ops)", "href": "/ui/ops", "key": "ops"},
    {"label": "Quản lý Lĩnh vực", "href": "/ui/fields", "key": "fields"},
    {"label": "Duyệt bài", "href": "/ui/reviews", "key": "reviews"},
    {"label": "Xuất bản", "href": "/ui/publishes", "key": "publishes"},
    {"label": "Lỗi kỹ thuật", "href": "/ui/technical", "key": "technical"},
    {"label": "Cài đặt", "href": "/ui/settings", "key": "settings"},
]


def _nav_items(active_key: str, *, field_id: int | None = None) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    for item in NAV_ITEMS:
        is_active = item["key"] == active_key
        # Nếu đang ở trang Policy, vẫn bôi đen menu "Quản lý Lĩnh vực"
        if active_key == "policy" and item["key"] == "fields":
            is_active = True
            
        items.append(
            {
                **item,
                "active": is_active,
            }
        )
    return items


def _display_field_status(field: Package) -> str:
    if field.is_paused:
        return "Tạm dừng"
    if field.is_active:
        return "Đang hoạt động"
    return "Chưa kích hoạt"


def _format_utc_datetime(value: object) -> str | None:
    if value is None:
        return None
    if not hasattr(value, "astimezone"):
        return None
    if getattr(value, "tzinfo", None) is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _display_processing_failure_stage(stage: str | None) -> str:
    return {
        "content_precheck": "Kiểm tra dữ liệu đầu vào thất bại",
        "content_filter": "Bộ lọc nội dung thất bại",
        "summary": "Tóm tắt AI thất bại",
        "summary_validation": "Xác thực tóm tắt AI thất bại",
        "standards_check": "Kiểm tra tiêu chuẩn thất bại",
        "edit": "Biên tập AI thất bại",
        "edit_validation": "Xác thực nội dung biên tập thất bại",
        "recheck": "Tái kiểm tra nội dung thất bại",
    }.get(stage or "", "Xử lý AI thất bại")


def _field_label(name: str | None, package_id: int) -> str:
    normalized = (name or "").strip()
    return normalized or f"Field {package_id}"


async def _load_processing_failures_by_field(
    session: AsyncSession,
    *,
    field_ids: list[int],
) -> dict[int, dict[str, object]]:
    if not field_ids:
        return {}

    rows = (
        await session.execute(
            select(
                ProcessedArticle.package_id,
                ProcessedArticle.failure_stage,
                ProcessedArticle.failure_message,
                ProcessedArticle.failed_at,
            )
            .where(
                ProcessedArticle.package_id.in_(field_ids),
                ProcessedArticle.failure_stage.is_not(None),
            )
            .order_by(
                ProcessedArticle.package_id.asc(),
                ProcessedArticle.failed_at.desc().nullslast(),
                ProcessedArticle.id.desc(),
            )
        )
    ).all()

    failures_by_field: dict[int, dict[str, object]] = {}
    for package_id, failure_stage, failure_message, failed_at in rows:
        bucket = failures_by_field.setdefault(
            package_id,
            {
                "count": 0,
                "by_stage": {},
                "recent": [],
            },
        )
        bucket["count"] = int(bucket["count"]) + 1
        by_stage = bucket["by_stage"]
        by_stage[failure_stage] = int(by_stage.get(failure_stage, 0)) + 1
        recent = bucket["recent"]
        if len(recent) < 3:
            recent.append(
                {
                    "stage": failure_stage,
                    "stage_label": _display_processing_failure_stage(failure_stage),
                    "message": failure_message or "Hệ thống không nhận được kết quả hợp lệ từ bước xử lý này.",
                    "failed_at": _format_utc_datetime(failed_at),
                }
            )

    return failures_by_field


async def _load_collection_issues_by_field(
    session: AsyncSession,
    *,
    field_ids: list[int],
) -> dict[int, list[dict[str, str | None]]]:
    if not field_ids:
        return {}

    rows = (
        await session.execute(
            select(
                RawArticle.title,
                RawArticle.url,
                RawArticle.fetch_status,
                RawArticle.normalization_status,
                RawArticle.package_ids,
            ).where(
                RawArticle.fetch_status.is_not(None),
                RawArticle.fetch_status != "fetched",
            )
        )
    ).all()

    issues_by_field: dict[int, list[dict[str, str | None]]] = {field_id: [] for field_id in field_ids}
    field_id_set = set(field_ids)
    for title, url, fetch_status, normalization_status, package_ids in rows:
        for field_id in package_ids or []:
            if field_id not in field_id_set:
                continue
            if len(issues_by_field[field_id]) >= 3:
                continue
            issues_by_field[field_id].append(
                {
                    "title": title,
                    "url": url,
                    "fetch_status": fetch_status,
                    "normalization_status": normalization_status,
                }
            )
    return issues_by_field


async def _field_directory_context(
    session: AsyncSession,
    q: str | None = None,
    readiness: str | None = None,
    lifecycle: str | None = None,
) -> dict[str, object]:
    search_query = (q or "").strip()
    readiness_filter = (readiness or "all").strip().lower()
    lifecycle_filter = (lifecycle or "all").strip().lower()

    total_fields = await session.scalar(select(func.count(Package.id))) or 0
    active_fields = await session.scalar(
        select(func.count(Package.id)).where(Package.is_active.is_(True), Package.is_paused.is_(False))
    ) or 0
    paused_fields = await session.scalar(
        select(func.count(Package.id)).where(Package.is_paused.is_(True))
    ) or 0
    inactive_fields = await session.scalar(
        select(func.count(Package.id)).where(Package.is_active.is_(False), Package.is_paused.is_(False))
    ) or 0

    query = select(Package)
    if search_query:
        query = query.where(Package.name.ilike(f"%{search_query}%"))
    query = query.order_by(Package.id.desc())
    # Chống tràn RAM: Tạm thời limit 100 kết quả mới nhất cho trang danh mục
    query = query.limit(100)

    fields = (await session.scalars(query)).all()

    source_rows = (
        await session.execute(
            select(FieldSource.package_id, func.count(FieldSource.id))
            .group_by(FieldSource.package_id)
        )
    ).all()
    slot_rows = (
        await session.execute(
            select(ScheduleSlot.package_id, func.count(ScheduleSlot.id))
            .group_by(ScheduleSlot.package_id)
        )
    ).all()
    sources_by_field = {field_id: count for field_id, count in source_rows}
    slots_by_field = {field_id: count for field_id, count in slot_rows}
    processed_rows = (
        await session.execute(
            select(ProcessedArticle.package_id, ProcessedArticle.status, func.count(ProcessedArticle.id))
            .group_by(ProcessedArticle.package_id, ProcessedArticle.status)
        )
    ).all()
    processed_by_field: dict[int, dict[str, int]] = {}
    for field_id, status, count in processed_rows:
        processed_by_field.setdefault(field_id, {})[status] = int(count)

    raw_rows = (await session.execute(select(RawArticle.package_ids))).scalars().all()
    raw_counts_by_field: dict[int, int] = {}
    for package_ids in raw_rows:
        for field_id in package_ids or []:
            raw_counts_by_field[field_id] = raw_counts_by_field.get(field_id, 0) + 1

    readiness_overview = await build_field_readiness_overview(session)
    readiness_by_field = {item.field_id: item for item in readiness_overview.items}
    failures_by_field = await _load_processing_failures_by_field(
        session,
        field_ids=[field.id for field in fields],
    )

    items: list[dict[str, object]] = []
    for field in fields:
        readiness = readiness_by_field.get(field.id)
        ready_for_activation = readiness.ready_for_activation if readiness else False
        if readiness_filter == "ready" and not ready_for_activation:
            continue
        if readiness_filter == "not_ready" and ready_for_activation:
            continue
        if lifecycle_filter != "all" and field.status != lifecycle_filter:
            continue

        status_counts = processed_by_field.get(field.id, {})
        pending_count = int(status_counts.get("pending_review", 0))
        approved_count = int(status_counts.get("approved", 0))
        published_count = int(status_counts.get("published", 0))
        rejected_count = int(status_counts.get("rejected", 0))
        failure_info = failures_by_field.get(field.id, {"count": 0, "by_stage": {}, "recent": []})
        failure_by_stage = failure_info["by_stage"]
        items.append(
            {
                "id": field.id,
                "name": field.name,
                "description": field.description,
                "status": field.status,
                "status_label": _display_field_status(field),
                "is_active": field.is_active,
                "is_paused": field.is_paused,
                "created_at_label": _format_utc_datetime(field.created_at),
                "sources_count": int(sources_by_field.get(field.id, 0)),
                "slots_count": int(slots_by_field.get(field.id, 0)),
                "ready_for_activation": ready_for_activation,
                "blockers_count": readiness.blockers_count if readiness else 0,
                "warnings_count": readiness.warnings_count if readiness else 0,
                "raw_count": int(raw_counts_by_field.get(field.id, 0)),
                "processed_count": int(sum(status_counts.values())),
                "pending_count": pending_count,
                "approved_count": approved_count,
                "published_count": published_count,
                "rejected_count": rejected_count,
                "total_count": int(raw_counts_by_field.get(field.id, 0)),
                "failure_count": int(failure_info["count"]),
                "failure_summary": " · ".join(
                    f"{_display_processing_failure_stage(stage)}: {count}" for stage, count in failure_by_stage.items()
                ),
            }
        )

    return {
        "items": items,
        "q": search_query,
        "readiness": readiness_filter,
        "lifecycle": lifecycle_filter,
        "summary": {
            "total": int(total_fields),
            "active": int(active_fields),
            "paused": int(paused_fields),
            "inactive": int(inactive_fields),
        },
    }


async def _dashboard_context(session: AsyncSession) -> dict[str, object]:
    dashboard = await build_dashboard(session)
    queue_overview = await build_queue_overview(session)
    cost_summary = await build_cost_summary(session)
    return {
        "dashboard": dashboard,
        "queue_overview": queue_overview,
        "cost_summary": cost_summary,
    }


async def _technical_workspace_context(
    session: AsyncSession,
    *,
    source_days: int = 14,
    failure_days: int = 7,
) -> dict[str, object]:
    source_days = max(1, min(source_days, 60))
    failure_days = max(1, min(failure_days, 30))

    now_utc = datetime.now(UTC)
    source_cutoff = now_utc - timedelta(days=source_days - 1)
    failure_cutoff = now_utc - timedelta(days=failure_days - 1)

    source_daily_rows = (
        await session.execute(
            select(
                func.date(RawArticle.collected_at).label("day"),
                func.count(RawArticle.id).label("collected_total"),
                func.coalesce(func.sum(case((RawArticle.fetch_status == "fetched", 1), else_=0)), 0).label(
                    "fetch_ok"
                ),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                RawArticle.fetch_status.is_not(None),
                                case((RawArticle.fetch_status != "fetched", 1), else_=0),
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("fetch_failed"),
                func.coalesce(
                    func.sum(case((RawArticle.normalization_status == "normalized", 1), else_=0)),
                    0,
                ).label("normalized_ok"),
            )
            .where(RawArticle.collected_at >= source_cutoff)
            .group_by(func.date(RawArticle.collected_at))
            .order_by(func.date(RawArticle.collected_at).desc())
        )
    ).all()

    failure_daily_rows = (
        await session.execute(
            select(
                func.date(ProcessedArticle.failed_at).label("day"),
                func.coalesce(
                    func.sum(case((ProcessedArticle.failure_stage == "content_precheck", 1), else_=0)),
                    0,
                ).label("input_precheck_failures"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                ProcessedArticle.failure_stage.in_(["summary_validation", "edit_validation"]),
                                1,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("output_validation_failures"),
            )
            .where(
                ProcessedArticle.failed_at.is_not(None),
                ProcessedArticle.failed_at >= source_cutoff,
                ProcessedArticle.failure_stage.is_not(None),
            )
            .group_by(func.date(ProcessedArticle.failed_at))
            .order_by(func.date(ProcessedArticle.failed_at).desc())
        )
    ).all()

    source_map: dict[str, dict[str, int]] = {}
    for day, collected_total, fetch_ok, fetch_failed, normalized_ok in source_daily_rows:
        source_map[str(day)] = {
            "collected_total": int(collected_total or 0),
            "fetch_ok": int(fetch_ok or 0),
            "fetch_failed": int(fetch_failed or 0),
            "normalized_ok": int(normalized_ok or 0),
        }

    failure_map: dict[str, dict[str, int]] = {}
    for day, input_precheck_failures, output_validation_failures in failure_daily_rows:
        failure_map[str(day)] = {
            "input_precheck_failures": int(input_precheck_failures or 0),
            "output_validation_failures": int(output_validation_failures or 0),
        }

    def _pct(numerator: int, denominator: int) -> float:
        if denominator <= 0:
            return 0.0
        return round((numerator * 100.0) / denominator, 1)

    source_quality_by_day: list[dict[str, object]] = []
    for offset in range(source_days):
        day_key = (now_utc - timedelta(days=offset)).date().isoformat()
        source_bucket = source_map.get(day_key, {})
        failure_bucket = failure_map.get(day_key, {})
        collected_total = int(source_bucket.get("collected_total", 0))
        fetch_ok = int(source_bucket.get("fetch_ok", 0))
        fetch_failed = int(source_bucket.get("fetch_failed", 0))
        normalized_ok = int(source_bucket.get("normalized_ok", 0))
        input_precheck_failures = int(failure_bucket.get("input_precheck_failures", 0))
        output_validation_failures = int(failure_bucket.get("output_validation_failures", 0))
        source_quality_by_day.append(
            {
                "day": day_key,
                "collected_total": collected_total,
                "fetch_ok": fetch_ok,
                "fetch_failed": fetch_failed,
                "normalized_ok": normalized_ok,
                "input_precheck_failures": input_precheck_failures,
                "output_validation_failures": output_validation_failures,
                "fetch_success_rate": _pct(fetch_ok, collected_total),
                "normalize_success_rate": _pct(normalized_ok, collected_total),
            }
        )

    failure_causes_rows = (
        await session.execute(
            select(
                ProcessedArticle.failure_code,
                ProcessedArticle.failure_stage,
                func.count(ProcessedArticle.id),
                func.coalesce(func.sum(case((ProcessedArticle.retryable.is_(True), 1), else_=0)), 0),
            )
            .where(
                ProcessedArticle.failure_stage.is_not(None),
                ProcessedArticle.failed_at.is_not(None),
                ProcessedArticle.failed_at >= failure_cutoff,
            )
            .group_by(ProcessedArticle.failure_code, ProcessedArticle.failure_stage)
            .order_by(func.count(ProcessedArticle.id).desc(), ProcessedArticle.failure_code.asc())
        )
    ).all()

    failure_causes: list[dict[str, object]] = []
    for failure_code, failure_stage, total_count, retryable_count in failure_causes_rows:
        total = int(total_count or 0)
        retryable = int(retryable_count or 0)
        failure_causes.append(
            {
                "failure_code": failure_code or "unknown_failure",
                "failure_stage": failure_stage,
                "failure_stage_label": _display_processing_failure_stage(failure_stage),
                "total_count": total,
                "retryable_count": retryable,
                "non_retryable_count": max(total - retryable, 0),
            }
        )

    recent_failure_rows = (
        await session.execute(
            select(
                ProcessedArticle.id,
                ProcessedArticle.failure_stage,
                ProcessedArticle.failure_code,
                ProcessedArticle.failure_message,
                ProcessedArticle.failed_at,
                RawArticle.title,
                Package.name,
                Package.id,
            )
            .join(RawArticle, RawArticle.id == ProcessedArticle.raw_article_id)
            .join(Package, Package.id == ProcessedArticle.package_id)
            .where(
                ProcessedArticle.status == "processing",
                ProcessedArticle.failure_stage.is_not(None),
            )
            .order_by(ProcessedArticle.failed_at.desc().nullslast(), ProcessedArticle.id.desc())
            .limit(30)
        )
    ).all()

    recent_failures: list[dict[str, object]] = []
    for (
        processed_article_id,
        failure_stage,
        failure_code,
        failure_message,
        failed_at,
        article_title,
        package_name,
        package_id,
    ) in recent_failure_rows:
        recent_failures.append(
            {
                "processed_article_id": int(processed_article_id),
                "failure_stage": failure_stage,
                "failure_stage_label": _display_processing_failure_stage(failure_stage),
                "failure_code": failure_code or "unknown_failure",
                "failure_message": failure_message
                or "Hệ thống không nhận được kết quả hợp lệ từ bước xử lý này.",
                "failed_at": _format_utc_datetime(failed_at),
                "article_title": article_title,
                "field_name": package_name,
                "field_id": int(package_id),
            }
        )

    total_processing_failures = int(sum(item["total_count"] for item in failure_causes))
    total_retryable_failures = int(sum(item["retryable_count"] for item in failure_causes))
    total_non_retryable_failures = int(sum(item["non_retryable_count"] for item in failure_causes))

    return {
        "failure_window_days": failure_days,
        "source_window_days": source_days,
        "failure_causes": failure_causes,
        "recent_failures": recent_failures,
        "source_quality_by_day": source_quality_by_day,
        "total_processing_failures": total_processing_failures,
        "total_retryable_failures": total_retryable_failures,
        "total_non_retryable_failures": total_non_retryable_failures,
        "last_updated_at": now_utc.strftime("%H:%M:%S %d/%m/%Y"),
    }


async def _load_pending_review_workspace(
    session: AsyncSession,
    *,
    field_id: int | None = None,
) -> dict[str, object]:
    rows = (
        await session.execute(
            select(
                ProcessedArticle,
                RawArticle.title,
                RawArticle.url,
                RawArticle.published_at,
                RawArticle.source,
                RawArticle.raw_content,
                Package.name,
                Package.keywords,
                Package.description,
                Package.id,
            )
            .join(RawArticle, RawArticle.id == ProcessedArticle.raw_article_id)
            .join(Package, Package.id == ProcessedArticle.package_id)
            .where(ProcessedArticle.status == review_service.PENDING_STATUS, ProcessedArticle.failure_stage.is_(None))
            .order_by(Package.name.asc(), RawArticle.published_at.desc().nullslast(), ProcessedArticle.id.asc())
        )
    ).all()
    failure_rows = (
        await session.execute(
            select(
                ProcessedArticle,
                RawArticle.title,
                RawArticle.published_at,
                Package.name,
                Package.id,
            )
            .join(RawArticle, RawArticle.id == ProcessedArticle.raw_article_id)
            .join(Package, Package.id == ProcessedArticle.package_id)
            .where(ProcessedArticle.status == "processing", ProcessedArticle.failure_stage.is_not(None))
            .order_by(Package.name.asc(), ProcessedArticle.failed_at.desc().nullslast(), ProcessedArticle.id.desc())
        )
    ).all()
    priority_rule_rows = (
        await session.execute(
            select(PriorityRule.package_id, PriorityRule.instruction_text)
            .where(PriorityRule.is_active.is_(True))
            .order_by(PriorityRule.package_id.asc(), PriorityRule.sort_order.asc(), PriorityRule.id.asc())
        )
    ).all()
    priority_by_field: dict[int, list[str]] = {}
    for package_id, instruction_text in priority_rule_rows:
        priority_by_field.setdefault(package_id, []).append(instruction_text)

    field_counts: dict[int, int] = {}
    field_names: dict[int, str] = {}
    for _, _, _, _, _, _, package_name, _, _, package_id in rows:
        field_counts[package_id] = field_counts.get(package_id, 0) + 1
        field_names[package_id] = _field_label(package_name, package_id)
    failure_counts: dict[int, int] = {}
    for _, _, _, package_name, package_id in failure_rows:
        failure_counts[package_id] = failure_counts.get(package_id, 0) + 1
        field_names[package_id] = _field_label(package_name, package_id)

    available_fields = [
        {
            "id": package_id,
            "name": field_names[package_id],
            "pending_count": field_counts.get(package_id, 0),
            "failure_count": failure_counts.get(package_id, 0),
        }
        for package_id in sorted(field_names, key=lambda pid: field_names[pid].lower())
    ]
    selected_field_id = field_id if field_id in field_names else (available_fields[0]["id"] if available_fields else None)

    items: list[dict[str, object]] = []
    for (
        article,
        title,
        source_url,
        source_published_at,
        source_name,
        raw_content,
        package_name,
        keywords,
        package_description,
        package_id,
    ) in rows:
        if selected_field_id is not None and package_id != selected_field_id:
            continue
        package_name_label = _field_label(package_name, package_id)
        try:
            score = score_candidate(
                title=title,
                content=raw_content or article.edited_content or article.summary,
                keywords=keywords,
                published_at=source_published_at or datetime.now(UTC),
                package_name=package_name_label,
                package_description=package_description,
                priority_rule_instructions=priority_by_field.get(package_id, []),
            )
        except Exception:
            score = 0
        items.append(
            {
                "id": article.id,
                "package_id": article.package_id,
                "package_name": package_name_label,
                "raw_article_id": article.raw_article_id,
                "title": title,
                "summary": article.summary,
                "edited_content": article.edited_content,
                "status": article.status,
                "reject_reason": article.reject_reason,
                "approved_at": article.approved_at,
                "source_url": source_url,
                "source_name": source_name or "Nguồn chưa rõ",
                "source_published_at": _format_utc_datetime(source_published_at),
                "score": round(score),
            }
        )

    selected_field_name = None
    selected_pending_count = 0
    selected_failure_count = 0
    for item in available_fields:
        if item["id"] == selected_field_id:
            selected_field_name = item["name"]
            selected_pending_count = item["pending_count"]
            selected_failure_count = item["failure_count"]
            break

    processing_failures: list[dict[str, object]] = []
    for article, title, source_published_at, package_name, package_id in failure_rows:
        if selected_field_id is not None and package_id != selected_field_id:
            continue
        processing_failures.append(
            {
                "id": article.id,
                "title": title,
                "package_name": _field_label(package_name, package_id),
                "failure_stage": article.failure_stage,
                "failure_stage_label": _display_processing_failure_stage(article.failure_stage),
                "failure_message": article.failure_message or "Hệ thống không nhận được kết quả hợp lệ từ bước xử lý này.",
                "failed_at": _format_utc_datetime(article.failed_at),
                "source_published_at": _format_utc_datetime(source_published_at),
                "retryable": getattr(article, "retryable", False),
            }
        )

    return {
        "items": items,
        "fields": available_fields,
        "selected_field_id": selected_field_id,
        "selected_field_name": selected_field_name,
        "selected_pending_count": selected_pending_count,
        "selected_failure_count": selected_failure_count,
        "processing_failures": processing_failures,
        "total_pending": len(rows),
    }


async def _load_review_card(session: AsyncSession, article_id: int) -> dict[str, object]:
    row = await session.execute(
        select(
            ProcessedArticle,
            RawArticle.title,
            RawArticle.url,
            RawArticle.published_at,
            RawArticle.source,
            RawArticle.raw_content,
            Package,
        )
        .join(RawArticle, RawArticle.id == ProcessedArticle.raw_article_id)
        .join(Package, Package.id == ProcessedArticle.package_id)
        .where(ProcessedArticle.id == article_id)
    )
    result = row.first()
    if result is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết")
    article, title, source_url, source_published_at, source_name, raw_content, package = result
    priority_rule_rows = (
        await session.execute(
            select(PriorityRule.instruction_text)
            .where(PriorityRule.package_id == article.package_id, PriorityRule.is_active.is_(True))
            .order_by(PriorityRule.sort_order.asc(), PriorityRule.id.asc())
        )
    ).scalars().all()
    try:
        score = score_candidate(
            title=title,
            content=raw_content or article.edited_content or article.summary,
            keywords=package.keywords,
            published_at=source_published_at or datetime.now(UTC),
            package_name=package.name,
            package_description=package.description,
            priority_rule_instructions=list(priority_rule_rows),
        )
    except Exception:
        score = 0
    return {
        "id": article.id,
        "package_id": article.package_id,
        "package_name": package.name or f"Field {article.package_id}",
        "raw_article_id": article.raw_article_id,
        "title": title,
        "summary": article.summary,
        "edited_content": article.edited_content,
        "status": article.status,
        "reject_reason": article.reject_reason,
        "approved_at": article.approved_at,
        "source_url": source_url,
        "source_name": source_name or "Nguồn chưa rõ",
        "source_published_at": _format_utc_datetime(source_published_at),
        "score": round(score),
    }


def _render_template(name: str, context: dict[str, object]) -> str:
    template = templates.get_template(name)
    return template.render(**context)


async def _field_setup_context(session: AsyncSession, field_id: int) -> dict[str, object]:
    workspace = await field_service.get_field_setup(session, field_id)
    failures_by_field = await _load_processing_failures_by_field(session, field_ids=[field_id])
    collection_issues_by_field = await _load_collection_issues_by_field(session, field_ids=[field_id])
    processing_failures = failures_by_field.get(field_id, {"count": 0, "by_stage": {}, "recent": []})
    return {
        "workspace": workspace,
        "field": workspace.field,
        "readiness": workspace.readiness,
        "policy_summary": workspace.policy_summary,
        "sources": workspace.sources,
        "slots": workspace.schedule_slots,
        "field_id": field_id,
        "processing_failures": processing_failures,
        "collection_issues": collection_issues_by_field.get(field_id, []),
    }


async def _policy_workspace_context(session: AsyncSession, field_id: int) -> dict[str, object]:
    workspace = await policy_service.get_policy_workspace(session, field_id=field_id)
    field_name = await session.scalar(select(Package.name).where(Package.id == field_id))
    return {
        "workspace": workspace,
        "field_id": field_id,
        "field_name": field_name or f"Field {field_id}",
        "summary": workspace.summary,
        "field_settings": workspace.field_settings,
        "content_filters": workspace.content_filters,
        "priority_rules": workspace.priority_rules,
        "editorial_rules": workspace.editorial_rules,
    }


def _publish_form_state(form_state: dict[str, object] | None = None) -> dict[str, object]:
    state = dict(form_state or {})
    channels = state.get("channels")
    if not channels:
        channels = ["xml"]
    elif isinstance(channels, str):
        channels = [channels]
    return {
        "selected_article_ids": [int(item) for item in state.get("selected_article_ids", [])],
        "channels": channels,
        "xml_root_tag": state.get("xml_root_tag", "UpdatePlugContent"),
        "xml_article_tag": state.get("xml_article_tag", "Article"),
        "xml_include_summary": bool(state.get("xml_include_summary", True)),
        "xml_include_content": bool(state.get("xml_include_content", True)),
        "telegram_format": state.get("telegram_format", "title_summary_link"),
    }


async def _publish_workspace_context(
    session: AsyncSession,
    *,
    field_id: int | None = None,
    group_errors: dict[int, str] | None = None,
    form_states: dict[int, dict[str, object]] | None = None,
) -> dict[str, object]:
    all_response = await publish_service.list_approved_for_publish(session)
    response = await publish_service.list_approved_for_publish(session, field_id=field_id)
    all_field_ids = sorted({item.package_id for item in all_response.items})
    field_names: dict[int, str] = {}
    field_chat_ids: dict[int, str | None] = {}
    if all_field_ids:
        rows = (
            await session.execute(
                select(Package.id, Package.name, Package.test_group_chat_id)
                .where(Package.id.in_(all_field_ids))
                .order_by(Package.id.asc())
            )
        ).all()
        field_names = {field_id: field_name for field_id, field_name, _ in rows}
        field_chat_ids = {field_id: test_group_chat_id for field_id, _, test_group_chat_id in rows}

    groups: list[dict[str, object]] = []
    by_field: dict[int, list[dict[str, object]]] = {}
    for item in response.items:
        by_field.setdefault(item.package_id, []).append(
            {
                "id": item.id,
                "package_id": item.package_id,
                "raw_article_id": item.raw_article_id,
                "title": item.title,
                "summary": item.summary,
                "edited_content": item.edited_content,
                "status": item.status,
                "approved_at": item.approved_at,
            }
        )

    total_articles = 0
    for field_id in sorted(by_field):
        articles = by_field[field_id]
        total_articles += len(articles)
        form_state = _publish_form_state((form_states or {}).get(field_id))
        groups.append(
            {
                "field_id": field_id,
                "field_name": field_names.get(field_id, f"Field {field_id}"),
                "approved_count": len(articles),
                "articles": articles,
                "error_message": (group_errors or {}).get(field_id),
                "form_state": form_state,
                "telegram_chat_id": field_chat_ids.get(field_id),
            }
        )

    return {
        "groups": groups,
        "group_count": len(groups),
        "total_articles": total_articles,
        "is_empty": len(groups) == 0,
        "field_filters": [
            {
                "id": item_field_id,
                "name": field_names.get(item_field_id, f"Field {item_field_id}"),
                "count": len([item for item in all_response.items if item.package_id == item_field_id]),
            }
            for item_field_id in all_field_ids
        ],
        "selected_field_id": field_id,
    }


def _form_values(body: bytes) -> dict[str, str]:
    parsed = parse_qs(body.decode(), keep_blank_values=True)
    return {key: values[-1] for key, values in parsed.items()}


def _as_bool(value: str | None, *, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _textarea_lines(value: str | None) -> list[str]:
    if value is None:
        return []
    return [line.strip() for line in value.splitlines() if line.strip()]


def _build_x_source_notes(values: dict[str, str]) -> str | None:
    lines = []
    if values.get("x_collection_mode"):
        lines.append(f"X mode: {values['x_collection_mode']}")
    if values.get("x_include_reposts"):
        lines.append(f"X include reposts: {values['x_include_reposts']}")
    if values.get("x_include_replies"):
        lines.append(f"X include replies: {values['x_include_replies']}")
    existing_notes = (values.get("notes") or "").strip()
    if existing_notes:
        lines.append(existing_notes)
    return "\n".join(lines) if lines else None


def _source_create_payload(values: dict[str, str]) -> field_schemas.FieldSourceCreate:
    platform = (values.get("platform") or "web").strip().lower()
    source_kind = values.get("source_kind", "")
    collection_method = values.get("collection_method", "")
    entry_value = values.get("entry_value", "")
    notes = values.get("notes") or None
    if platform == "x":
        source_kind = "x_account"
        collection_method = "official_api_poll"
        entry_value = values.get("x_handle", "")
        notes = _build_x_source_notes(values)
    return field_schemas.FieldSourceCreate(
        source_name=values.get("source_name", ""),
        platform=platform,
        source_kind=source_kind,
        collection_method=collection_method,
        entry_value=entry_value,
        priority=values.get("priority", "100") or "100",
        enabled=_as_bool(values.get("enabled"), default=True),
        trust_tier=values.get("trust_tier", "B"),
        is_experimental=_as_bool(values.get("is_experimental"), default=False),
        notes=notes,
    )


def _slot_create_payload(values: dict[str, str]) -> field_schemas.ScheduleSlotCreate:
    return field_schemas.ScheduleSlotCreate(
        slot_name=values.get("slot_name", ""),
        is_active=_as_bool(values.get("is_active"), default=True),
        deadline_time=values.get("deadline_time", ""),
        timezone=values.get("timezone", ""),
        delivery_target=values.get("delivery_target", ""),
        requires_manual_review=_as_bool(values.get("requires_manual_review"), default=True),
        collection_window_hours=values.get("collection_window_hours", "24") or "24",
        collection_cutoff_minutes_before_deadline=(
            values.get("collection_cutoff_minutes_before_deadline", "60") or "60"
        ),
        dedup_lookback_hours=values.get("dedup_lookback_hours", "24") or "24",
        notes=values.get("notes") or None,
    )


def _field_update_payload(values: dict[str, str]) -> field_schemas.FieldUpdate:
    return field_schemas.FieldUpdate(
        description=(values.get("description") or "").strip() or None,
        keywords=(values.get("keywords") or "").strip() or None,
        output_folder=(values.get("output_folder") or "").strip() or None,
        test_group_chat_id=(values.get("test_group_chat_id") or "").strip() or None,
        top_n_per_cycle=values.get("top_n_per_cycle") or None,
        minimum_priority_score=values.get("minimum_priority_score") or None,
        collection_window_hours=values.get("collection_window_hours") or None,
        collect_schedule=(values.get("collect_schedule") or "").strip() or None,
        process_schedule=(values.get("process_schedule") or "").strip() or None,
        publish_schedule=(values.get("publish_schedule") or "").strip() or None,
    )


def _ui_error_messages(error: object) -> list[str]:
    if isinstance(error, ValidationError):
        return [item["msg"] for item in error.errors()]
    if isinstance(error, dict):
        messages = []
        primary = error.get("message")
        if isinstance(primary, str) and primary:
            messages.append(primary)
        for item in error.get("blockers", []):
            if isinstance(item, dict) and item.get("message"):
                messages.append(str(item["message"]))
        return messages or ["Biểu mẫu chưa hợp lệ"]
    if isinstance(error, str) and error:
        return [error]
    return ["Biểu mẫu chưa hợp lệ"]


def _content_filter_create_payload(values: dict[str, str]) -> policy_schemas.ContentFilterRuleCreate:
    return policy_schemas.ContentFilterRuleCreate(
        name=values.get("name", ""),
        severity=values.get("severity", ""),
        enabled=_as_bool(values.get("enabled"), default=True),
        order=values.get("order", "1") or "1",
        instruction=values.get("instruction", ""),
        examples_positive=_textarea_lines(values.get("examples_positive")),
        examples_negative=_textarea_lines(values.get("examples_negative")),
    )


def _content_filter_update_payload(values: dict[str, str]) -> policy_schemas.ContentFilterRuleUpdate:
    return policy_schemas.ContentFilterRuleUpdate(
        name=values.get("name", ""),
        severity=values.get("severity", ""),
        enabled=_as_bool(values.get("enabled"), default=True),
        order=values.get("order", "1") or "1",
        instruction=values.get("instruction", ""),
        examples_positive=_textarea_lines(values.get("examples_positive")),
        examples_negative=_textarea_lines(values.get("examples_negative")),
    )


def _simple_rule_create_payload(values: dict[str, str]) -> policy_schemas.SimpleRuleCreate:
    return policy_schemas.SimpleRuleCreate(
        name=values.get("name", ""),
        enabled=_as_bool(values.get("enabled"), default=True),
        order=values.get("order", "1") or "1",
        instruction=values.get("instruction", ""),
    )


def _simple_rule_update_payload(values: dict[str, str]) -> policy_schemas.SimpleRuleUpdate:
    return policy_schemas.SimpleRuleUpdate(
        name=values.get("name", ""),
        enabled=_as_bool(values.get("enabled"), default=True),
        order=values.get("order", "1") or "1",
        instruction=values.get("instruction", ""),
    )


def _find_content_filter_rule(
    workspace: policy_schemas.PolicyWorkspaceResponse, rule_id: int
) -> policy_schemas.ContentFilterRuleOut:
    for rule in workspace.content_filters:
        if rule.id == rule_id:
            return rule
    raise HTTPException(status_code=404, detail="content filter rule not found")


def _find_simple_rule(
    rules: list[policy_schemas.SimpleRuleOut], rule_id: int, *, detail: str
) -> policy_schemas.SimpleRuleOut:
    for rule in rules:
        if rule.id == rule_id:
            return rule
    raise HTTPException(status_code=404, detail=detail)


@router.get("/")
async def ui_root() -> RedirectResponse:
    return RedirectResponse(url="/ui/ops")


@router.get("/ops")
async def ui_ops(request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="ops/dashboard.html",
        context={
            "page_title": "Tổng quan Hệ thống",
            "nav_items": _nav_items("ops"),
        },
    )


@router.get("/technical")
async def ui_technical_issues(
    request: Request,
    failure_days: int = 7,
    source_days: int = 14,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    context = {
        "page_title": "Lỗi kỹ thuật",
        "nav_items": _nav_items("technical"),
        **(await _technical_workspace_context(session, source_days=source_days, failure_days=failure_days)),
    }
    return templates.TemplateResponse(
        request=request,
        name="ops/technical_issues.html",
        context=context,
    )


@router.get("/partials/technical/summary")
async def ui_technical_summary_partial(
    request: Request,
    failure_days: int = 7,
    source_days: int = 14,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    context = await _technical_workspace_context(session, source_days=source_days, failure_days=failure_days)
    return templates.TemplateResponse(
        request=request,
        name="partials/technical/summary.html",
        context=context,
    )


@router.post("/partials/reviews/bulk-approve")
async def ui_bulk_approve_reviews(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    form = await request.form()
    raw_ids = form.getlist("article_ids")
    failed_ids: list[str] = []
    for raw_id in raw_ids:
        try:
            article_id = int(raw_id)
        except (ValueError, TypeError):
            continue
        try:
            await review_service.approve_review(session, article_id)
        except Exception:
            logger.warning("bulk_approve_skip_article", article_id=raw_id)
            failed_ids.append(str(raw_id))
    if failed_ids and not (len(raw_ids) - len(failed_ids)):
        return HTMLResponse(
            content='<p class="text-sm text-red-700 font-medium">Duyệt thất bại, vui lòng thử lại.</p>',
            status_code=500,
        )
    return HTMLResponse(content="", headers={"HX-Refresh": "true"})


@router.get("/reviews")
async def ui_reviews(
    request: Request,
    field_id: int | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    try:
        context = {
            "page_title": "Hàng đợi Duyệt bài",
            "nav_items": _nav_items("reviews"),
            **(await _load_pending_review_workspace(session, field_id=field_id)),
        }
    except Exception:
        logger.exception("ui_reviews_load_failed", field_id=field_id, path=str(request.url.path))
        raise
    if request.headers.get("HX-Request") == "true":
        return templates.TemplateResponse(
            request=request,
            name="partials/reviews/queue_region.html",
            context=context,
        )
    return templates.TemplateResponse(
        request=request,
        name="reviews/queue.html",
        context=context,
    )


@router.get("/fields/new")
async def ui_field_new(request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="fields/new.html",
        context={
            "page_title": "Tạo Lĩnh vực mới",
            "nav_items": _nav_items("ops"),
            "values": {},
            "errors": [],
        },
    )


@router.get("/fields")
async def ui_fields_directory(
    request: Request,
    q: str | None = None,
    readiness: str | None = None,
    lifecycle: str | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    context = {
        **(await _field_directory_context(session, q=q, readiness=readiness, lifecycle=lifecycle)),
        "page_title": "Danh mục Field",
        "nav_items": _nav_items("fields"),
    }
    if request.headers.get("HX-Request") == "true":
        return templates.TemplateResponse(
            request=request,
            name="partials/fields/table.html",
            context=context,
        )
    return templates.TemplateResponse(
        request=request,
        name="fields/index.html",
        context=context,
    )


def _render_field_new_errors(
    request: Request,
    *,
    values: dict[str, str],
    errors: list[str],
) -> object:
    context = {
        "page_title": "Tạo Lĩnh vực mới",
        "nav_items": _nav_items("ops"),
        "values": values,
        "errors": errors,
    }
    if request.headers.get("HX-Request") == "true":
        return HTMLResponse(content=_render_template("partials/fields/new_form.html", context))
    return templates.TemplateResponse(
        request=request,
        name="fields/new.html",
        context=context,
    )


@router.post("/fields/new")
async def ui_field_create(request: Request, session: AsyncSession = Depends(get_db_session)) -> object:
    values = _form_values(await request.body())
    name = (values.get("name") or "").strip()
    description = (values.get("description") or "").strip()
    errors: list[str] = []

    if not name:
        errors.append("Tên lĩnh vực không được để trống")
    if not description:
        errors.append("Mô tả chi tiết không được để trống")
    if len(name) > FIELD_NAME_MAX_LENGTH:
        errors.append(f"Tên lĩnh vực không được vượt quá {FIELD_NAME_MAX_LENGTH} ký tự")
    if len(description) > FIELD_DESCRIPTION_MAX_LENGTH:
        errors.append(f"Mô tả chi tiết không được vượt quá {FIELD_DESCRIPTION_MAX_LENGTH} ký tự")

    if errors:
        return _render_field_new_errors(
            request,
            values={
                "name": values.get("name", ""),
                "description": values.get("description", ""),
            },
            errors=errors,
        )

    package = Package(
        name=name,
        description=description,
        is_active=False,
        is_paused=False,
    )
    session.add(package)
    await session.commit()
    await session.refresh(package)

    redirect_url = f"/ui/fields/{package.id}/setup"
    return HTMLResponse(content="", headers={"HX-Redirect": redirect_url})


@router.delete("/fields/{field_id}", response_class=HTMLResponse)
async def ui_field_delete(field_id: int, session: AsyncSession = Depends(get_db_session)) -> HTMLResponse:
    package = await session.get(Package, field_id)
    if package is None:
        raise HTTPException(status_code=404, detail="field not found")

    await session.delete(package)
    await session.commit()
    return HTMLResponse(content="")


@router.get("/publishes")
async def ui_publishes(
    request: Request,
    field_id: int | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    context = {
        **(await _publish_workspace_context(session, field_id=field_id)),
        "page_title": "Quản lý Xuất bản",
        "nav_items": _nav_items("publishes"),
    }
    if request.headers.get("HX-Request") == "true":
        return templates.TemplateResponse(
            request=request,
            name="partials/publishes/groups_section.html",
            context=context,
        )
    return templates.TemplateResponse(
        request=request,
        name="publishes/workspace.html",
        context=context,
    )


@router.get("/fields/{field_id}/setup")
async def ui_field_setup(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    context = await _field_setup_context(session, field_id)
    return templates.TemplateResponse(
        request=request,
        name="fields/setup.html",
        context={
            **context,
            "page_title": "Cấu hình Lĩnh vực",
            "nav_items": _nav_items("fields", field_id=field_id),
        },
    )


@router.get("/fields/{field_id}/policy")
async def ui_field_policy_workspace(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    context = await _policy_workspace_context(session, field_id)
    return templates.TemplateResponse(
        request=request,
        name="policy/workspace.html",
        context={
            **context,
            "page_title": "Cấu hình AI (Policy Engine)",
            "nav_items": _nav_items("policy", field_id=field_id),
        },
    )


@router.post("/partials/publishes/{field_id}/run", response_class=HTMLResponse)
async def ui_run_publish_for_field(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    form = await request.form()
    article_ids = [int(v) for v in form.getlist("article_ids") if str(v).strip()]
    channels = [v for v in form.getlist("channels") if str(v).strip()]
    _XML_TAG_RE = __import__("re").compile(r"^[A-Za-z_][\w.-]{0,63}$")
    raw_root_tag = (form.get("xml_root_tag") or "UpdatePlugContent").strip() or "UpdatePlugContent"
    raw_article_tag = (form.get("xml_article_tag") or "Article").strip() or "Article"
    if not _XML_TAG_RE.match(raw_root_tag) or not _XML_TAG_RE.match(raw_article_tag):
        raise HTTPException(status_code=400, detail="Tên thẻ XML không hợp lệ (chỉ cho phép chữ, số, dấu gạch dưới).")
    xml_format = publish_service.XMLFormatConfig(
        root_tag=raw_root_tag,
        article_tag=raw_article_tag,
        include_summary="xml_include_summary" in form,
        include_content="xml_include_content" in form,
    )
    telegram_format = publish_service.TelegramFormatConfig(
        mode=(form.get("telegram_format") or "title_summary_link") or "title_summary_link",
    )
    form_state = {
        "selected_article_ids": article_ids,
        "channels": channels,
        "xml_root_tag": xml_format.root_tag,
        "xml_article_tag": xml_format.article_tag,
        "xml_include_summary": xml_format.include_summary,
        "xml_include_content": xml_format.include_content,
        "telegram_format": telegram_format.mode,
    }
    try:
        result = await publish_service.run_publish_for_field(
            session,
            field_id,
            article_ids=article_ids,
            channels=channels,
            xml_format=xml_format,
            telegram_format=telegram_format,
        )
        feedback_variant = "error" if result.result.failed and result.result.published == 0 else "success"
        feedback_message = result.message
    except HTTPException as exc:
        if exc.status_code != 400:
            raise
        result = None
        feedback_variant = "error"
        feedback_message = str(exc.detail)

    error_message = None
    if result is not None and result.result.failed and result.result.published == 0:
        if result.result.errors:
            first_error = result.result.errors[0]
            error_message = f"Kênh {first_error.get('channel', 'unknown')} gặp lỗi: {first_error.get('failure_message', feedback_message)}"
        else:
            error_message = feedback_message
    elif feedback_variant == "error":
        error_message = feedback_message

    context = await _publish_workspace_context(
        session,
        group_errors={field_id: error_message} if error_message else {},
        form_states={field_id: form_state},
    )
    html = "".join(
        [
            _render_template("partials/publishes/groups_section.html", context),
            _render_template(
                "partials/publishes/feedback.html",
                {
                    "message": feedback_message,
                    "field_id": field_id,
                    "published": result.result.published if result else 0,
                    "files": result.result.files if result else 0,
                    "failed": result.result.failed if result else 0,
                    "variant": feedback_variant,
                    "oob_swap": "outerHTML:#publishes-feedback-region",
                },
            ),
        ]
    )
    return HTMLResponse(content=html)


@router.get("/partials/fields/{field_id}/readiness-panel")
async def ui_field_readiness_panel(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/fields/readiness_panel.html",
        context=await _field_setup_context(session, field_id),
    )


@router.get("/partials/fields/{field_id}/policy/content-filters/new")
async def ui_policy_content_filter_new(field_id: int, request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/content_filter_form.html",
        context={
            "field_id": field_id,
            "values": {},
            "errors": [],
            "mode": "create",
            "action_url": f"/ui/partials/fields/{field_id}/policy/content-filters",
            "cancel_url": f"/ui/partials/fields/{field_id}/policy/content-filters/new/empty",
        },
    )


@router.get("/partials/fields/{field_id}/policy/content-filters/new/empty")
async def ui_policy_content_filter_new_empty(field_id: int, request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/content_filter_form_empty.html",
        context={"field_id": field_id},
    )


@router.get("/partials/fields/{field_id}/policy/priority-rules/new")
async def ui_policy_priority_rule_new(field_id: int, request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/priority_rule_form.html",
        context={
            "field_id": field_id,
            "values": {},
            "errors": [],
            "mode": "create",
            "action_url": f"/ui/partials/fields/{field_id}/policy/priority-rules",
            "cancel_url": f"/ui/partials/fields/{field_id}/policy/priority-rules/new/empty",
        },
    )


@router.get("/partials/fields/{field_id}/policy/priority-rules/new/empty")
async def ui_policy_priority_rule_new_empty(field_id: int, request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/priority_rule_form_empty.html",
        context={"field_id": field_id},
    )


@router.get("/partials/fields/{field_id}/policy/editorial-rules/new")
async def ui_policy_editorial_rule_new(field_id: int, request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/editorial_rule_form.html",
        context={
            "field_id": field_id,
            "values": {},
            "errors": [],
            "mode": "create",
            "action_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules",
            "cancel_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules/new/empty",
        },
    )


@router.get("/partials/fields/{field_id}/policy/editorial-rules/new/empty")
async def ui_policy_editorial_rule_new_empty(field_id: int, request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/editorial_rule_form_empty.html",
        context={"field_id": field_id},
    )


@router.get("/partials/fields/{field_id}/policy/content-filters/{rule_id}")
async def ui_policy_content_filter_row(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    workspace = await policy_service.get_policy_workspace(session, field_id=field_id)
    rule = _find_content_filter_rule(workspace, rule_id)
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/content_filter_row.html",
        context={"field_id": field_id, "rule": rule},
    )


@router.get("/partials/fields/{field_id}/policy/priority-rules/{rule_id}")
async def ui_policy_priority_rule_row(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    workspace = await policy_service.get_policy_workspace(session, field_id=field_id)
    rule = _find_simple_rule(workspace.priority_rules, rule_id, detail="priority rule not found")
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/priority_rule_row.html",
        context={"field_id": field_id, "rule": rule},
    )


@router.get("/partials/fields/{field_id}/policy/editorial-rules/{rule_id}")
async def ui_policy_editorial_rule_row(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    workspace = await policy_service.get_policy_workspace(session, field_id=field_id)
    rule = _find_simple_rule(workspace.editorial_rules, rule_id, detail="editorial rule not found")
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/editorial_rule_row.html",
        context={"field_id": field_id, "rule": rule},
    )


@router.get("/partials/fields/{field_id}/policy/content-filters/{rule_id}/edit")
async def ui_policy_content_filter_edit(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    workspace = await policy_service.get_policy_workspace(session, field_id=field_id)
    rule = _find_content_filter_rule(workspace, rule_id)
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/content_filter_form.html",
        context={
            "field_id": field_id,
            "rule_id": rule_id,
            "values": {
                "name": rule.name,
                "severity": rule.severity,
                "enabled": "true" if rule.enabled else "false",
                "order": str(rule.order),
                "instruction": rule.instruction,
                "examples_positive": "\n".join(rule.examples_positive),
                "examples_negative": "\n".join(rule.examples_negative),
            },
            "errors": [],
            "mode": "edit",
            "action_url": f"/ui/partials/fields/{field_id}/policy/content-filters/{rule_id}",
            "cancel_url": f"/ui/partials/fields/{field_id}/policy/content-filters/{rule_id}",
        },
    )


@router.get("/partials/fields/{field_id}/policy/priority-rules/{rule_id}/edit")
async def ui_policy_priority_rule_edit(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    workspace = await policy_service.get_policy_workspace(session, field_id=field_id)
    rule = _find_simple_rule(workspace.priority_rules, rule_id, detail="priority rule not found")
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/priority_rule_form.html",
        context={
            "field_id": field_id,
            "rule_id": rule_id,
            "values": {
                "name": rule.name,
                "enabled": "true" if rule.enabled else "false",
                "order": str(rule.order),
                "instruction": rule.instruction,
            },
            "errors": [],
            "mode": "edit",
            "action_url": f"/ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}",
            "cancel_url": f"/ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}",
        },
    )


@router.get("/partials/fields/{field_id}/policy/editorial-rules/{rule_id}/edit")
async def ui_policy_editorial_rule_edit(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    workspace = await policy_service.get_policy_workspace(session, field_id=field_id)
    rule = _find_simple_rule(workspace.editorial_rules, rule_id, detail="editorial rule not found")
    return templates.TemplateResponse(
        request=request,
        name="partials/policy/editorial_rule_form.html",
        context={
            "field_id": field_id,
            "rule_id": rule_id,
            "values": {
                "name": rule.name,
                "enabled": "true" if rule.enabled else "false",
                "order": str(rule.order),
                "instruction": rule.instruction,
            },
            "errors": [],
            "mode": "edit",
            "action_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}",
            "cancel_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}",
        },
    )


@router.post("/partials/fields/{field_id}/policy/content-filters")
async def ui_policy_create_content_filter(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    values = _form_values(await request.body())
    try:
        payload = _content_filter_create_payload(values)
        await policy_service.create_content_filter_rule(session, field_id=field_id, payload=payload)
    except ValidationError as exc:
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/content_filter_form.html",
            context={
                "field_id": field_id,
                "values": values,
                "errors": _ui_error_messages(exc),
                "mode": "create",
                "action_url": f"/ui/partials/fields/{field_id}/policy/content-filters",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/content-filters/new/empty",
            },
        )
    except HTTPException as exc:
        if exc.status_code not in {400, 409}:
            raise
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/content_filter_form.html",
            context={
                "field_id": field_id,
                "values": values,
                "errors": _ui_error_messages(exc.detail),
                "mode": "create",
                "action_url": f"/ui/partials/fields/{field_id}/policy/content-filters",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/content-filters/new/empty",
            },
        )

    context = await _policy_workspace_context(session, field_id)
    return HTMLResponse(
        _render_template("partials/policy/content_filter_form_empty.html", {"field_id": field_id})
        + _render_template(
            "partials/policy/content_filters_section.html",
            {**context, "oob_swap": "outerHTML:#policy-content-filters-section"},
        )
        + _render_template(
            "partials/policy/snapshot.html",
            {**context, "oob_swap": "outerHTML:#policy-snapshot-panel"},
        )
    )


@router.post("/partials/fields/{field_id}/policy/priority-rules")
async def ui_policy_create_priority_rule(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    values = _form_values(await request.body())
    try:
        payload = _simple_rule_create_payload(values)
        await policy_service.create_priority_rule(session, field_id=field_id, payload=payload)
    except ValidationError as exc:
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/priority_rule_form.html",
            context={
                "field_id": field_id,
                "values": values,
                "errors": _ui_error_messages(exc),
                "mode": "create",
                "action_url": f"/ui/partials/fields/{field_id}/policy/priority-rules",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/priority-rules/new/empty",
            },
        )
    except HTTPException as exc:
        if exc.status_code not in {400, 409}:
            raise
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/priority_rule_form.html",
            context={
                "field_id": field_id,
                "values": values,
                "errors": _ui_error_messages(exc.detail),
                "mode": "create",
                "action_url": f"/ui/partials/fields/{field_id}/policy/priority-rules",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/priority-rules/new/empty",
            },
        )

    context = await _policy_workspace_context(session, field_id)
    return HTMLResponse(
        _render_template("partials/policy/priority_rule_form_empty.html", {"field_id": field_id})
        + _render_template(
            "partials/policy/priority_rules_section.html",
            {**context, "oob_swap": "outerHTML:#policy-priority-rules-section"},
        )
        + _render_template(
            "partials/policy/snapshot.html",
            {**context, "oob_swap": "outerHTML:#policy-snapshot-panel"},
        )
    )


@router.post("/partials/fields/{field_id}/policy/editorial-rules")
async def ui_policy_create_editorial_rule(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    values = _form_values(await request.body())
    try:
        payload = _simple_rule_create_payload(values)
        await policy_service.create_editorial_rule(session, field_id=field_id, payload=payload)
    except ValidationError as exc:
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/editorial_rule_form.html",
            context={
                "field_id": field_id,
                "values": values,
                "errors": _ui_error_messages(exc),
                "mode": "create",
                "action_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules/new/empty",
            },
        )
    except HTTPException as exc:
        if exc.status_code not in {400, 409}:
            raise
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/editorial_rule_form.html",
            context={
                "field_id": field_id,
                "values": values,
                "errors": _ui_error_messages(exc.detail),
                "mode": "create",
                "action_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules/new/empty",
            },
        )

    context = await _policy_workspace_context(session, field_id)
    return HTMLResponse(
        _render_template("partials/policy/editorial_rule_form_empty.html", {"field_id": field_id})
        + _render_template(
            "partials/policy/editorial_rules_section.html",
            {**context, "oob_swap": "outerHTML:#policy-editorial-rules-section"},
        )
        + _render_template(
            "partials/policy/snapshot.html",
            {**context, "oob_swap": "outerHTML:#policy-snapshot-panel"},
        )
    )


@router.patch("/partials/fields/{field_id}/policy/content-filters/{rule_id}")
async def ui_policy_update_content_filter(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    values = _form_values(await request.body())
    try:
        payload = _content_filter_update_payload(values)
        result = await policy_service.update_content_filter_rule(session, field_id=field_id, rule_id=rule_id, payload=payload)
    except ValidationError as exc:
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/content_filter_form.html",
            context={
                "field_id": field_id,
                "rule_id": rule_id,
                "values": values,
                "errors": _ui_error_messages(exc),
                "mode": "edit",
                "action_url": f"/ui/partials/fields/{field_id}/policy/content-filters/{rule_id}",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/content-filters/{rule_id}",
            },
        )
    except HTTPException as exc:
        if exc.status_code not in {400, 409}:
            raise
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/content_filter_form.html",
            context={
                "field_id": field_id,
                "rule_id": rule_id,
                "values": values,
                "errors": _ui_error_messages(exc.detail),
                "mode": "edit",
                "action_url": f"/ui/partials/fields/{field_id}/policy/content-filters/{rule_id}",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/content-filters/{rule_id}",
            },
        )

    context = await _policy_workspace_context(session, field_id)
    return HTMLResponse(
        _render_template("partials/policy/content_filter_row.html", {"field_id": field_id, "rule": result.rule})
        + _render_template(
            "partials/policy/snapshot.html",
            {**context, "oob_swap": "outerHTML:#policy-snapshot-panel"},
        )
    )


@router.patch("/partials/fields/{field_id}/policy/priority-rules/{rule_id}")
async def ui_policy_update_priority_rule(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    values = _form_values(await request.body())
    try:
        payload = _simple_rule_update_payload(values)
        result = await policy_service.update_priority_rule(session, field_id=field_id, rule_id=rule_id, payload=payload)
    except ValidationError as exc:
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/priority_rule_form.html",
            context={
                "field_id": field_id,
                "rule_id": rule_id,
                "values": values,
                "errors": _ui_error_messages(exc),
                "mode": "edit",
                "action_url": f"/ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}",
            },
        )
    except HTTPException as exc:
        if exc.status_code not in {400, 409}:
            raise
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/priority_rule_form.html",
            context={
                "field_id": field_id,
                "rule_id": rule_id,
                "values": values,
                "errors": _ui_error_messages(exc.detail),
                "mode": "edit",
                "action_url": f"/ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}",
            },
        )

    context = await _policy_workspace_context(session, field_id)
    return HTMLResponse(
        _render_template("partials/policy/priority_rule_row.html", {"field_id": field_id, "rule": result.rule})
        + _render_template(
            "partials/policy/snapshot.html",
            {**context, "oob_swap": "outerHTML:#policy-snapshot-panel"},
        )
    )


@router.patch("/partials/fields/{field_id}/policy/editorial-rules/{rule_id}")
async def ui_policy_update_editorial_rule(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    values = _form_values(await request.body())
    try:
        payload = _simple_rule_update_payload(values)
        result = await policy_service.update_editorial_rule(session, field_id=field_id, rule_id=rule_id, payload=payload)
    except ValidationError as exc:
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/editorial_rule_form.html",
            context={
                "field_id": field_id,
                "rule_id": rule_id,
                "values": values,
                "errors": _ui_error_messages(exc),
                "mode": "edit",
                "action_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}",
            },
        )
    except HTTPException as exc:
        if exc.status_code not in {400, 409}:
            raise
        return templates.TemplateResponse(
            request=request,
            name="partials/policy/editorial_rule_form.html",
            context={
                "field_id": field_id,
                "rule_id": rule_id,
                "values": values,
                "errors": _ui_error_messages(exc.detail),
                "mode": "edit",
                "action_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}",
                "cancel_url": f"/ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}",
            },
        )

    context = await _policy_workspace_context(session, field_id)
    return HTMLResponse(
        _render_template("partials/policy/editorial_rule_row.html", {"field_id": field_id, "rule": result.rule})
        + _render_template(
            "partials/policy/snapshot.html",
            {**context, "oob_swap": "outerHTML:#policy-snapshot-panel"},
        )
    )


@router.delete("/partials/fields/{field_id}/policy/content-filters/{rule_id}")
async def ui_policy_delete_content_filter(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    _ = request
    await policy_service.delete_content_filter_rule(session, field_id=field_id, rule_id=rule_id)
    context = await _policy_workspace_context(session, field_id)
    return HTMLResponse(
        _render_template(
            "partials/policy/content_filters_section.html",
            {**context, "oob_swap": "outerHTML:#policy-content-filters-section"},
        )
        + _render_template(
            "partials/policy/snapshot.html",
            {**context, "oob_swap": "outerHTML:#policy-snapshot-panel"},
        )
    )


@router.delete("/partials/fields/{field_id}/policy/priority-rules/{rule_id}")
async def ui_policy_delete_priority_rule(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    _ = request
    await policy_service.delete_priority_rule(session, field_id=field_id, rule_id=rule_id)
    context = await _policy_workspace_context(session, field_id)
    return HTMLResponse(
        _render_template(
            "partials/policy/priority_rules_section.html",
            {**context, "oob_swap": "outerHTML:#policy-priority-rules-section"},
        )
        + _render_template(
            "partials/policy/snapshot.html",
            {**context, "oob_swap": "outerHTML:#policy-snapshot-panel"},
        )
    )


@router.delete("/partials/fields/{field_id}/policy/editorial-rules/{rule_id}")
async def ui_policy_delete_editorial_rule(
    field_id: int,
    rule_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    _ = request
    await policy_service.delete_editorial_rule(session, field_id=field_id, rule_id=rule_id)
    context = await _policy_workspace_context(session, field_id)
    return HTMLResponse(
        _render_template(
            "partials/policy/editorial_rules_section.html",
            {**context, "oob_swap": "outerHTML:#policy-editorial-rules-section"},
        )
        + _render_template(
            "partials/policy/snapshot.html",
            {**context, "oob_swap": "outerHTML:#policy-snapshot-panel"},
        )
    )


def _source_form_context(field_id: int, values: dict[str, str], errors: list[str]) -> dict[str, object]:
    platform = (values.get("platform") or "web").strip().lower()
    normalized_values = {"platform": platform, **values}
    return {
        "field_id": field_id,
        "values": normalized_values,
        "errors": errors,
        "platform_partial": (
            "partials/fields/source_platform_x.html" if platform == "x" else "partials/fields/source_platform_web.html"
        ),
    }


@router.get("/partials/fields/{field_id}/source-form")
async def ui_field_source_form(field_id: int, request: Request, platform: str | None = None) -> object:
    values = dict(request.query_params)
    values["platform"] = (platform or values.get("platform") or "web").strip().lower()
    return templates.TemplateResponse(
        request=request,
        name="partials/fields/source_form.html",
        context=_source_form_context(field_id, values, []),
    )


@router.get("/partials/fields/{field_id}/source-platform-config")
async def ui_field_source_platform_config(
    field_id: int,
    request: Request,
    platform: str | None = None,
) -> object:
    values = dict(request.query_params)
    if platform is not None:
        values["platform"] = platform
    context = _source_form_context(field_id, values, [])
    return templates.TemplateResponse(
        request=request,
        name=context["platform_partial"],
        context=context,
    )


@router.get("/partials/fields/{field_id}/source-form/empty")
async def ui_field_source_form_empty(field_id: int, request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/fields/source_form_empty.html",
        context={"field_id": field_id},
    )


@router.post("/partials/fields/{field_id}/sources")
async def ui_field_create_source(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    values = _form_values(await request.body())
    try:
        payload = _source_create_payload(values)
        await field_service.create_field_source(session, field_id, payload)
    except ValidationError as exc:
        return templates.TemplateResponse(
            request=request,
            name="partials/fields/source_form.html",
            context=_source_form_context(field_id, values, _ui_error_messages(exc)),
        )
    except HTTPException as exc:
        if exc.status_code != 400:
            raise
        detail = exc.detail
        return templates.TemplateResponse(
            request=request,
            name="partials/fields/source_form.html",
            context=_source_form_context(field_id, values, _ui_error_messages(detail)),
        )

    context = await _field_setup_context(session, field_id)
    form_html = _render_template("partials/fields/source_form_empty.html", {"field_id": field_id})
    section_html = _render_template(
        "partials/fields/sources_table.html",
        {**context, "oob_swap": "outerHTML:#field-sources-section"},
    )
    readiness_html = _render_template(
        "partials/fields/readiness_panel.html",
        {**context, "oob_swap": "outerHTML:#field-readiness-panel"},
    )
    return HTMLResponse(form_html + section_html + readiness_html)


@router.post("/partials/fields/{field_id}/settings")
async def ui_field_update_settings(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    values = _form_values(await request.body())
    try:
        payload = _field_update_payload(values)
        await field_service.update_field(session, field_id, payload)
    except ValidationError as exc:
        context = await _field_setup_context(session, field_id)
        return templates.TemplateResponse(
            request=request,
            name="partials/fields/operational_settings.html",
            context={**context, "values": values, "errors": _ui_error_messages(exc)},
        )
    except HTTPException as exc:
        if exc.status_code not in {400, 409}:
            raise
        context = await _field_setup_context(session, field_id)
        return templates.TemplateResponse(
            request=request,
            name="partials/fields/operational_settings.html",
            context={**context, "values": values, "errors": _ui_error_messages(exc.detail)},
        )

    context = await _field_setup_context(session, field_id)
    return HTMLResponse(
        _render_template(
            "partials/fields/operational_settings.html",
            {**context, "oob_swap": "outerHTML:#field-operational-settings"},
        )
        + _render_template(
            "partials/fields/readiness_panel.html",
            {**context, "oob_swap": "outerHTML:#field-readiness-panel"},
        )
    )


@router.get("/partials/fields/{field_id}/slot-form")
async def ui_field_slot_form(field_id: int, request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/fields/slot_form.html",
        context={"field_id": field_id, "values": {}, "errors": []},
    )


@router.get("/partials/fields/{field_id}/slot-form/empty")
async def ui_field_slot_form_empty(field_id: int, request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/fields/slot_form_empty.html",
        context={"field_id": field_id},
    )


@router.post("/partials/fields/{field_id}/slots")
async def ui_field_create_slot(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    values = _form_values(await request.body())
    try:
        payload = _slot_create_payload(values)
        await field_service.create_schedule_slot(session, field_id, payload)
    except ValidationError as exc:
        return templates.TemplateResponse(
            request=request,
            name="partials/fields/slot_form.html",
            context={"field_id": field_id, "values": values, "errors": _ui_error_messages(exc)},
        )
    except HTTPException as exc:
        if exc.status_code != 400:
            raise
        detail = exc.detail
        return templates.TemplateResponse(
            request=request,
            name="partials/fields/slot_form.html",
            context={"field_id": field_id, "values": values, "errors": _ui_error_messages(detail)},
        )

    context = await _field_setup_context(session, field_id)
    form_html = _render_template("partials/fields/slot_form_empty.html", {"field_id": field_id})
    section_html = _render_template(
        "partials/fields/slots_table.html",
        {**context, "oob_swap": "outerHTML:#field-slots-section"},
    )
    readiness_html = _render_template(
        "partials/fields/readiness_panel.html",
        {**context, "oob_swap": "outerHTML:#field-readiness-panel"},
    )
    return HTMLResponse(form_html + section_html + readiness_html)


@router.post("/partials/fields/{field_id}/activate")
async def ui_field_activate(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    _ = request
    await field_service.activate_field(session, field_id)
    return HTMLResponse(content="", headers={"HX-Refresh": "true"})


@router.post("/partials/fields/{field_id}/pause")
async def ui_field_pause(
    field_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    await field_service.pause_field(session, field_id)
    return HTMLResponse(content="", headers={"HX-Refresh": "true"})


@router.get("/partials/reviews/list")
async def ui_reviews_list(
    request: Request,
    field_id: int | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/reviews/queue_region.html",
        context=await _load_pending_review_workspace(session, field_id=field_id),
    )


@router.post("/partials/reviews/{article_id}/approve")
async def ui_reviews_approve(
    article_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    await review_service.approve_review(session, article_id)
    return HTMLResponse(content="", headers={"HX-Refresh": "true"})


@router.post("/partials/reviews/{article_id}/reject")
async def ui_reviews_reject(
    article_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    form = await request.form()
    reason = (form.get("reason") or "").strip()
    if not reason:
        return HTMLResponse(
            content='<p class="text-sm text-red-700 font-medium">Vui lòng nhập lý do loại bài.</p>',
            status_code=422,
        )
    try:
        await review_service.reject_review(session, article_id, reason)
    except Exception:
        return HTMLResponse(
            content='<p class="text-sm text-red-700 font-medium">Loại bài thất bại, vui lòng thử lại.</p>',
            status_code=500,
        )
    return HTMLResponse(content="", headers={"HX-Refresh": "true"})


@router.get("/partials/reviews/{article_id}/reject-actions")
async def ui_reviews_reject_actions(
    article_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/reviews/reject_actions.html",
        context={"article": await _load_review_card(session, article_id)},
    )


@router.get("/partials/reviews/{article_id}/reject-form")
async def ui_reviews_reject_form(
    article_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/reviews/reject_form.html",
        context={"article": await _load_review_card(session, article_id)},
    )


@router.get("/partials/reviews/edit-drawer/empty")
async def ui_reviews_edit_drawer_empty(request: Request) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/reviews/edit_drawer_empty.html",
        context={},
    )


@router.get("/partials/reviews/{article_id}/edit-drawer")
async def ui_reviews_edit_drawer(
    article_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> object:
    return templates.TemplateResponse(
        request=request,
        name="partials/reviews/edit_drawer.html",
        context={"article": await _load_review_card(session, article_id)},
    )


@router.post("/partials/reviews/{article_id}/save-edit")
async def ui_reviews_save_edit(
    article_id: int,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> HTMLResponse:
    form = await request.form()
    edited_content = (form.get("edited_content") or "").strip()
    await review_service.edit_review_content(session, article_id, edited_content)
    article = await _load_review_card(session, article_id)
    card_html = _render_template(
        "partials/reviews/article_card.html",
        {"article": article, "oob_swap": f"outerHTML:#article-card-{article_id}"},
    )
    drawer_html = _render_template("partials/reviews/edit_drawer_empty.html", {})
    return HTMLResponse(card_html + drawer_html)


@router.get("/partials/ops/health")
async def ui_ops_health(request: Request, session: AsyncSession = Depends(get_db_session)) -> object:
    context = await _dashboard_context(session)
    return templates.TemplateResponse(
        request=request,
        name="partials/ops/health.html",
        context=context,
    )


@router.get("/partials/ops/top-metrics")
async def ui_ops_top_metrics(request: Request, session: AsyncSession = Depends(get_db_session)) -> object:
    context = await _dashboard_context(session)
    return templates.TemplateResponse(
        request=request,
        name="partials/ops/top_metrics.html",
        context=context,
    )


@router.get("/partials/ops/queue-overview")
async def ui_ops_queue_overview(request: Request, session: AsyncSession = Depends(get_db_session)) -> object:
    context = await _dashboard_context(session)
    return templates.TemplateResponse(
        request=request,
        name="partials/ops/queue_overview.html",
        context=context,
    )


@router.get("/partials/ops/cost-summary")
async def ui_ops_cost_summary(request: Request, session: AsyncSession = Depends(get_db_session)) -> object:
    context = await _dashboard_context(session)
    return templates.TemplateResponse(
        request=request,
        name="partials/ops/cost_summary.html",
        context=context,
    )


@router.get("/partials/ops/all")
async def ui_ops_all(request: Request, session: AsyncSession = Depends(get_db_session)) -> object:
    """Single polling endpoint for the ops dashboard — returns all 4 blocks.

    The health block is rendered normally (primary swap target); the other
    three blocks carry ``hx-swap-oob`` attributes so HTMX places each one
    inside its designated container without additional round-trips.
    """
    context = await _dashboard_context(session)
    return templates.TemplateResponse(
        request=request,
        name="partials/ops/all.html",
        context=context,
    )


# ---------------------------------------------------------------------------
# Settings workspace
# ---------------------------------------------------------------------------

@router.get("/settings")
async def ui_settings(request: Request, session: AsyncSession = Depends(get_db_session)) -> object:
    settings_by_category = await settings_service.get_settings_by_category(session)
    return templates.TemplateResponse(
        request=request,
        name="settings/workspace.html",
        context={
            "page_title": "Cài đặt",
            "nav_items": _nav_items("settings"),
            "settings_by_category": settings_by_category,
            "category_labels": CATEGORY_LABELS,
            "api_keys": settings_service.get_masked_api_keys(),
            "cost_rates": settings_service.get_cost_rates_display(),
        },
    )


@router.get("/settings/partials/row/{key}")
async def ui_settings_row(key: str, request: Request, session: AsyncSession = Depends(get_db_session)) -> object:
    """Return a single settings table row (for HTMX OOB swap after edit/reset)."""
    all_settings = await settings_service.get_all_settings(session)
    item = next((s for s in all_settings if s["key"] == key), None)
    if item is None:
        raise HTTPException(status_code=404, detail=f"Setting '{key}' not found")
    return templates.TemplateResponse(
        request=request,
        name="partials/settings/row.html",
        context={"item": item},
    )


@router.get("/settings/partials/audit")
async def ui_settings_audit(request: Request, session: AsyncSession = Depends(get_db_session)) -> object:
    """Return rendered audit log table."""
    audit_log = await settings_service.get_audit_log(session, limit=50)
    return templates.TemplateResponse(
        request=request,
        name="partials/settings/audit.html",
        context={"audit_log": audit_log},
    )
