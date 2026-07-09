from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.core.models.schedule_slot import ScheduleSlot


@dataclass(slots=True)
class CollectionWindow:
    collection_start_at: datetime
    collection_end_at: datetime


@dataclass(slots=True)
class SlotValidationSummary:
    overall_status: str
    ready_for_activation: bool
    blockers: list[dict[str, str]]
    warnings: list[dict[str, str]]
    suggestions: list[dict[str, str]]


def build_collection_window(deadline_at: datetime, slot: ScheduleSlot) -> CollectionWindow:
    if deadline_at.tzinfo is None or deadline_at.tzinfo.utcoffset(deadline_at) is None:
        raise ValueError("deadline_at must be timezone-aware")

    try:
        slot_timezone = ZoneInfo(slot.timezone)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"slot timezone is invalid: {slot.timezone}") from exc

    normalized_deadline_at = deadline_at.astimezone(slot_timezone)
    collection_end_at = normalized_deadline_at - timedelta(minutes=slot.collection_cutoff_minutes_before_deadline)
    collection_start_at = collection_end_at - timedelta(hours=slot.collection_window_hours)
    return CollectionWindow(
        collection_start_at=collection_start_at,
        collection_end_at=collection_end_at,
    )


def validate_slot(
    *,
    slot_name: str,
    deadline_time: time | None,
    timezone: str,
    delivery_target: str,
    collection_window_hours: int,
    collection_cutoff_minutes_before_deadline: int,
    dedup_lookback_hours: int,
) -> SlotValidationSummary:
    normalized_slot_name = slot_name.strip()
    normalized_timezone = timezone.strip()
    normalized_delivery_target = delivery_target.strip()

    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    suggestions: list[dict[str, str]] = []

    target_label = normalized_slot_name or "slot này"

    if deadline_time is None:
        blockers.append(_blocker(target_label, "Vấn đề: Slot chưa có giờ deadline", "Cần làm: Nhập giờ deadline cho slot này"))

    if not normalized_timezone:
        blockers.append(_blocker(target_label, "Vấn đề: Slot chưa có múi giờ", "Cần làm: Chọn múi giờ cho slot này"))
    else:
        try:
            ZoneInfo(normalized_timezone)
        except ZoneInfoNotFoundError:
            blockers.append(_blocker(target_label, f"Vấn đề: Múi giờ \"{normalized_timezone}\" không hợp lệ", "Cần làm: Chọn múi giờ hợp lệ cho slot này"))

    if not normalized_delivery_target:
        blockers.append(
            _blocker(
                target_label,
                f'Vấn đề: Slot "{target_label}" chưa có target đầu ra',
                "Cần làm: Chọn target đầu ra cho slot này",
            )
        )

    if collection_window_hours <= 0:
        blockers.append(
            _blocker(
                target_label,
                f'Vấn đề: Slot "{target_label}" có cửa sổ thu thập không hợp lệ',
                "Cần làm: Đặt cửa sổ thu thập lớn hơn 0 giờ",
            )
        )

    if collection_cutoff_minutes_before_deadline < 0:
        blockers.append(
            _blocker(
                target_label,
                f'Vấn đề: Slot "{target_label}" có thời gian cutoff không hợp lệ',
                "Cần làm: Đặt thời gian cutoff từ 0 phút trở lên",
            )
        )

    if dedup_lookback_hours < 0:
        blockers.append(
            _blocker(
                target_label,
                f'Vấn đề: Slot "{target_label}" có thời gian nhìn lại không hợp lệ',
                "Cần làm: Đặt thời gian nhìn lại từ 0 giờ trở lên",
            )
        )

    ready_for_activation = not blockers
    overall_status = "ready" if ready_for_activation else "not_ready"

    return SlotValidationSummary(
        overall_status=overall_status,
        ready_for_activation=ready_for_activation,
        blockers=blockers,
        warnings=warnings,
        suggestions=suggestions,
    )


def _blocker(slot_name: str, message: str, action_hint: str) -> dict[str, str]:
    return {
        "scope": "slot",
        "target": slot_name,
        "message": message,
        "action_hint": action_hint,
    }
