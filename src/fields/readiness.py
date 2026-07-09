from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.core.models.package import Package
from src.fields.schedule_service import validate_slot
from src.fields.source_service import validate_source


@dataclass(slots=True)
class FieldReadinessResult:
    overall_status: str
    ready_for_activation: bool
    blockers: list[dict[str, str]]
    warnings: list[dict[str, str]]
    suggestions: list[dict[str, str]]


async def evaluate_field_readiness(session: AsyncSession, package_id: int) -> FieldReadinessResult:
    package = await _load_package_with_setup(session, package_id)

    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    suggestions: list[dict[str, str]] = []

    enabled_sources = [source for source in package.field_sources if source.enabled]
    if not enabled_sources:
        blockers.append(
            _blocker(
                "",
                "Vấn đề: Chưa có nguồn nào đang bật",
                "Cần làm: Bật ít nhất một nguồn cho field này",
            )
        )
    elif len(enabled_sources) == 1:
        warnings.append(
            _warning(
                "",
                "Lưu ý: Field hiện chỉ có một nguồn dữ liệu",
                "Khuyến nghị: Nên bổ sung ít nhất một nguồn dự phòng",
            )
        )
        suggestions.append(
            _suggestion(
                "",
                "Gợi ý: Nên có thêm một nguồn dự phòng cho field này",
                "Cần làm: Thêm ít nhất một nguồn ổn định khác",
            )
        )

    for source in enabled_sources:
        source_result = validate_source(
            source_name=source.source_name,
            platform=source.platform,
            source_kind=source.source_kind,
            collection_method=source.collection_method,
            entry_value=source.entry_value,
            enabled=source.enabled,
            trust_tier=source.trust_tier,
            is_experimental=source.is_experimental,
        )
        blockers.extend(source_result.blockers)
        warnings.extend(source_result.warnings)
        suggestions.extend(source_result.suggestions)

    active_content_filters = [
        rule
        for rule in package.content_filters
        if rule.is_active and rule.rule_name.strip() and rule.instruction_text.strip()
    ]
    if not active_content_filters:
        blockers.append(
            _blocker(
                "",
                "Vấn đề: Field chưa có bộ lọc nội dung",
                "Cần làm: Thêm ít nhất một quy tắc lọc nội dung đang bật",
            )
        )
    else:
        if not any(rule.severity == "hard_block" for rule in active_content_filters):
            warnings.append(
                _warning(
                    "",
                    "Lưu ý: Bộ lọc nội dung hiện chưa có quy tắc chặn cứng",
                    "Khuyến nghị: Nên bổ sung ít nhất một quy tắc hard_block",
                )
            )
            suggestions.append(
                _suggestion(
                    "",
                    "Gợi ý: Nên thêm quy tắc hard_block để chặn nội dung ngoài lĩnh vực rõ ràng hơn",
                    "Cần làm: Bổ sung ít nhất một content filter có mức hard_block",
                )
            )

        if not any((rule.examples_positive or "").strip() and (rule.examples_negative or "").strip() for rule in active_content_filters):
            warnings.append(
                _warning(
                    "",
                    "Lưu ý: Bộ lọc nội dung hiện chưa có ví dụ minh họa",
                    "Khuyến nghị: Nên bổ sung ví dụ đúng và sai để hệ thống hiểu rõ hơn",
                )
            )
            suggestions.append(
                _suggestion(
                    "",
                    "Gợi ý: Nên thêm ví dụ đúng và sai cho bộ lọc nội dung",
                    "Cần làm: Bổ sung examples positive và negative cho ít nhất một bộ lọc",
                )
            )

    active_priority_rules = [
        rule for rule in package.priority_rules if rule.is_active and rule.rule_name.strip() and rule.instruction_text.strip()
    ]
    if not active_priority_rules:
        blockers.append(
            _blocker(
                "",
                "Vấn đề: Field chưa có quy tắc ưu tiên",
                "Cần làm: Thêm ít nhất một quy tắc ưu tiên đang bật",
            )
        )

    active_editorial_rules = [
        rule for rule in package.editorial_rules if rule.is_active and rule.rule_name.strip() and rule.instruction_text.strip()
    ]
    if not active_editorial_rules:
        blockers.append(
            _blocker(
                "",
                "Vấn đề: Field chưa có quy tắc biên tập",
                "Cần làm: Thêm ít nhất một quy tắc biên tập đang bật",
            )
        )

    active_slots = [slot for slot in package.schedule_slots if slot.is_active]
    if not active_slots:
        blockers.append(
            _blocker(
                "",
                "Vấn đề: Chưa có mốc lịch nào đang bật",
                "Cần làm: Bật ít nhất một mốc lịch cho field này",
            )
        )
    else:
        for slot in active_slots:
            slot_result = validate_slot(
                slot_name=slot.slot_name,
                deadline_time=slot.deadline_time,
                timezone=slot.timezone,
                delivery_target=slot.delivery_target,
                collection_window_hours=slot.collection_window_hours,
                collection_cutoff_minutes_before_deadline=slot.collection_cutoff_minutes_before_deadline,
                dedup_lookback_hours=slot.dedup_lookback_hours,
            )
            blockers.extend(slot_result.blockers)
            warnings.extend(slot_result.warnings)
            suggestions.extend(slot_result.suggestions)

    ready_for_activation = not blockers
    overall_status = "ready" if ready_for_activation else "not_ready"

    return FieldReadinessResult(
        overall_status=overall_status,
        ready_for_activation=ready_for_activation,
        blockers=blockers,
        warnings=warnings,
        suggestions=suggestions,
    )


async def _load_package_with_setup(session: AsyncSession, package_id: int) -> Package:
    package = await session.scalar(
        select(Package)
        .options(selectinload(Package.field_sources))
        .options(selectinload(Package.content_filters))
        .options(selectinload(Package.priority_rules))
        .options(selectinload(Package.editorial_rules))
        .options(selectinload(Package.schedule_slots))
        .where(Package.id == package_id)
    )
    if package is None:
        raise HTTPException(status_code=404, detail="field not found")
    return package


def _blocker(target: str, message: str, action_hint: str) -> dict[str, str]:
    return {
        "scope": "field",
        "target": target,
        "message": message,
        "action_hint": action_hint,
    }


def _warning(target: str, message: str, action_hint: str) -> dict[str, str]:
    return {
        "scope": "field",
        "target": target,
        "message": message,
        "action_hint": action_hint,
    }


def _suggestion(target: str, message: str, action_hint: str) -> dict[str, str]:
    return {
        "scope": "field",
        "target": target,
        "message": message,
        "action_hint": action_hint,
    }
