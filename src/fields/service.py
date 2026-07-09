from __future__ import annotations

import openpyxl
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.core.models.field_source import FieldSource
from src.core.models.package import Package
from src.core.models.package_source import PackageSource
from src.core.models.schedule_slot import ScheduleSlot
from src.fields.readiness import FieldReadinessResult, evaluate_field_readiness
from src.fields.schedule_service import validate_slot
from src.fields.source_service import validate_source
from src.setup_assistant.schemas import SetupReviewResult
from src.setup_assistant.service import review_field_setup as _review_field_setup
from src.packages.service import DEFAULT_EXCEL_PATH, upsert_package_by_name
from src.fields import schemas


async def list_fields(session: AsyncSession) -> list[Package]:
    result = await session.scalars(select(Package).order_by(Package.id))
    return list(result.all())


async def create_field(session: AsyncSession, payload: schemas.FieldCreate) -> Package:
    data = payload.model_dump()
    data["name"] = data["name"].strip()
    if not data["name"]:
        raise HTTPException(status_code=400, detail="field name cannot be empty")
    # New fields start inactive and unpaused; activation must go through readiness checks.
    data["is_active"] = False
    data["is_paused"] = False

    field = Package(**data)
    session.add(field)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="field name already exists")
    await session.refresh(field)
    return field


async def update_field(session: AsyncSession, field_id: int, payload: schemas.FieldUpdate) -> Package:
    field = await session.get(Package, field_id)
    if field is None:
        raise HTTPException(status_code=404, detail="field not found")

    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates:
        if updates["name"] is None:
            raise HTTPException(status_code=400, detail="name cannot be null")
        updates["name"] = str(updates["name"]).strip()
        if not updates["name"]:
            raise HTTPException(status_code=400, detail="name cannot be empty")
    if "description" in updates:
        if updates["description"] is None:
            raise HTTPException(status_code=400, detail="description cannot be null")
        updates["description"] = str(updates["description"]).strip()
        if not updates["description"]:
            raise HTTPException(status_code=400, detail="description cannot be empty")

    for key, value in updates.items():
        setattr(field, key, value)

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="field name already exists")
    await session.refresh(field)
    return field


async def import_from_excel(session: AsyncSession, file_path: str | None = None) -> schemas.FieldImportResult:
    """Import fields from Excel and upsert package/source rows."""

    path = file_path or DEFAULT_EXCEL_PATH
    try:
        workbook = openpyxl.load_workbook(path)
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="excel file not found")
    except Exception as exc:  # openpyxl invalid file
        raise HTTPException(status_code=400, detail=f"failed to read excel: {exc}") from exc

    sheet = workbook.active
    imported = 0
    sources_created = 0

    for idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        if row is None:
            continue

        _, name, description, source_url = (row + (None, None, None, None))[:4]
        name = "" if name is None else str(name).strip()
        description = "" if description is None else str(description).strip()
        source_url = "" if source_url is None else str(source_url).strip()

        if not name or not description:
            raise HTTPException(status_code=400, detail=f"missing name or description at row {idx}")

        package, _ = await upsert_package_by_name(session, name, description)
        imported += 1

        if not source_url:
            continue

        existing_source = await session.scalar(
            select(PackageSource).where(
                PackageSource.package_id == package.id,
                PackageSource.source_url == source_url,
            )
        )
        if existing_source is not None:
            continue

        session.add(
            PackageSource(
                package_id=package.id,
                source_type="rss",
                source_url=source_url,
                source_name=name,
                discovered_by_ai=False,
                is_active=True,
            )
        )
        sources_created += 1

    await session.commit()
    return schemas.FieldImportResult(imported=imported, sources_created=sources_created)


async def review_field_setup_quality(name: str, description: str, sources: list[str]) -> SetupReviewResult:
    """Thin hook for the setup assistant from field-oriented flows."""

    return await _review_field_setup(name=name, description=description, sources=sources)


async def get_field_readiness(session: AsyncSession, field_id: int) -> FieldReadinessResult:
    """Evaluate whether a field setup is ready for activation."""

    return await evaluate_field_readiness(session, field_id)


async def list_field_sources(session: AsyncSession, field_id: int) -> list[FieldSource]:
    await _get_field(session, field_id)
    result = await session.scalars(
        select(FieldSource)
        .where(FieldSource.package_id == field_id)
        .order_by(FieldSource.priority.asc(), FieldSource.id.asc())
    )
    return list(result.all())


async def create_field_source(
    session: AsyncSession,
    field_id: int,
    payload: schemas.FieldSourceCreate,
) -> schemas.FieldSourceMutationResponse:
    await _get_field(session, field_id)
    source_data = _normalize_source_payload(payload.model_dump())
    validation = _validate_source_payload(source_data)
    if validation.blockers:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Nguồn chưa hợp lệ",
                "blockers": validation.blockers,
            },
        )

    source = FieldSource(package_id=field_id, **source_data)
    session.add(source)
    await session.commit()
    await session.refresh(source)
    return _build_source_mutation_response("Đã thêm nguồn", source, validation)


async def update_field_source(
    session: AsyncSession,
    field_id: int,
    source_id: int,
    payload: schemas.FieldSourceUpdate,
) -> schemas.FieldSourceMutationResponse:
    source = await _get_field_source(session, field_id, source_id)
    updates = payload.model_dump(exclude_unset=True)
    candidate = {
        "source_name": source.source_name,
        "platform": source.platform,
        "source_kind": source.source_kind,
        "collection_method": source.collection_method,
        "entry_value": source.entry_value,
        "priority": source.priority,
        "enabled": source.enabled,
        "trust_tier": source.trust_tier,
        "is_experimental": source.is_experimental,
        "notes": source.notes,
    }
    candidate.update(updates)
    source_data = _normalize_source_payload(candidate)
    validation = _validate_source_payload(source_data)
    if validation.blockers:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Nguồn chưa hợp lệ",
                "blockers": validation.blockers,
            },
        )

    for key, value in source_data.items():
        setattr(source, key, value)
    await session.commit()
    await session.refresh(source)
    return _build_source_mutation_response("Đã cập nhật nguồn", source, validation)


async def delete_field_source(session: AsyncSession, field_id: int, source_id: int) -> schemas.FieldSourceDeleteResponse:
    source = await _get_field_source(session, field_id, source_id)
    await session.delete(source)
    await session.commit()
    return schemas.FieldSourceDeleteResponse(message="Đã xóa nguồn")


async def list_schedule_slots(session: AsyncSession, field_id: int) -> list[ScheduleSlot]:
    await _get_field(session, field_id)
    result = await session.scalars(
        select(ScheduleSlot)
        .where(ScheduleSlot.package_id == field_id)
        .order_by(ScheduleSlot.deadline_time.asc(), ScheduleSlot.id.asc())
    )
    return list(result.all())


async def create_schedule_slot(
    session: AsyncSession,
    field_id: int,
    payload: schemas.ScheduleSlotCreate,
) -> schemas.ScheduleSlotMutationResponse:
    await _get_field(session, field_id)
    slot_data = _normalize_slot_payload(payload.model_dump())
    validation = _validate_slot_payload(slot_data)
    if validation.blockers:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Mốc lịch chưa hợp lệ",
                "blockers": validation.blockers,
            },
        )

    slot = ScheduleSlot(package_id=field_id, **slot_data)
    session.add(slot)
    await session.commit()
    await session.refresh(slot)
    return _build_slot_mutation_response("Đã thêm mốc lịch", slot, validation)


async def update_schedule_slot(
    session: AsyncSession,
    field_id: int,
    slot_id: int,
    payload: schemas.ScheduleSlotUpdate,
) -> schemas.ScheduleSlotMutationResponse:
    slot = await _get_schedule_slot(session, field_id, slot_id)
    updates = payload.model_dump(exclude_unset=True)
    candidate = {
        "slot_name": slot.slot_name,
        "is_active": slot.is_active,
        "deadline_time": slot.deadline_time,
        "timezone": slot.timezone,
        "delivery_target": slot.delivery_target,
        "requires_manual_review": slot.requires_manual_review,
        "collection_window_hours": slot.collection_window_hours,
        "collection_cutoff_minutes_before_deadline": slot.collection_cutoff_minutes_before_deadline,
        "dedup_lookback_hours": slot.dedup_lookback_hours,
        "notes": slot.notes,
    }
    candidate.update(updates)
    slot_data = _normalize_slot_payload(candidate)
    validation = _validate_slot_payload(slot_data)
    if validation.blockers:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Mốc lịch chưa hợp lệ",
                "blockers": validation.blockers,
            },
        )

    for key, value in slot_data.items():
        setattr(slot, key, value)
    await session.commit()
    await session.refresh(slot)
    return _build_slot_mutation_response("Đã cập nhật mốc lịch", slot, validation)


async def delete_schedule_slot(session: AsyncSession, field_id: int, slot_id: int) -> schemas.ScheduleSlotDeleteResponse:
    slot = await _get_schedule_slot(session, field_id, slot_id)
    await session.delete(slot)
    await session.commit()
    return schemas.ScheduleSlotDeleteResponse(message="Đã xóa mốc lịch")


async def get_field_setup(session: AsyncSession, field_id: int) -> schemas.FieldSetupWorkspace:
    field = await session.scalar(
        select(Package)
        .options(selectinload(Package.field_sources))
        .options(selectinload(Package.schedule_slots))
        .options(selectinload(Package.content_filters))
        .options(selectinload(Package.priority_rules))
        .options(selectinload(Package.editorial_rules))
        .where(Package.id == field_id)
    )
    if field is None:
        raise HTTPException(status_code=404, detail="field not found")

    readiness = await evaluate_field_readiness(session, field_id)
    return schemas.FieldSetupWorkspace(
        field=schemas.FieldOut.model_validate(field),
        sources=[schemas.FieldSourceOut.model_validate(item) for item in field.field_sources],
        schedule_slots=[schemas.ScheduleSlotOut.model_validate(item) for item in field.schedule_slots],
        policy_summary=_build_policy_summary(field),
        readiness=schemas.FieldReadinessOut.model_validate(readiness),
    )


async def activate_field(session: AsyncSession, field_id: int) -> schemas.FieldActionResponse:
    field = await session.get(Package, field_id)
    if field is None:
        raise HTTPException(status_code=404, detail="field not found")

    readiness = await evaluate_field_readiness(session, field_id)
    if readiness.blockers:
        return schemas.FieldActionResponse(
            message="Field chưa thể kích hoạt",
            ready_for_activation=False,
            blockers=[schemas.ReadinessMessage.model_validate(item) for item in readiness.blockers],
        )

    field.is_active = True
    field.is_paused = False
    await session.commit()
    await session.refresh(field)

    return schemas.FieldActionResponse(
        message="Field đã được kích hoạt thành công",
        field=schemas.FieldOut.model_validate(field),
        ready_for_activation=True,
    )


async def pause_field(session: AsyncSession, field_id: int) -> schemas.FieldActionResponse:
    field = await session.get(Package, field_id)
    if field is None:
        raise HTTPException(status_code=404, detail="field not found")

    field.is_paused = True
    await session.commit()
    await session.refresh(field)

    return schemas.FieldActionResponse(
        message="Field đã được tạm dừng",
        field=schemas.FieldOut.model_validate(field),
    )


async def _get_field(session: AsyncSession, field_id: int) -> Package:
    field = await session.get(Package, field_id)
    if field is None:
        raise HTTPException(status_code=404, detail="field not found")
    return field


async def _get_field_source(session: AsyncSession, field_id: int, source_id: int) -> FieldSource:
    source = await session.scalar(
        select(FieldSource).where(
            FieldSource.package_id == field_id,
            FieldSource.id == source_id,
        )
    )
    if source is None:
        raise HTTPException(status_code=404, detail="field source not found")
    return source


async def _get_schedule_slot(session: AsyncSession, field_id: int, slot_id: int) -> ScheduleSlot:
    slot = await session.scalar(
        select(ScheduleSlot).where(
            ScheduleSlot.package_id == field_id,
            ScheduleSlot.id == slot_id,
        )
    )
    if slot is None:
        raise HTTPException(status_code=404, detail="field schedule slot not found")
    return slot


def _normalize_source_payload(data: dict[str, object]) -> dict[str, object]:
    normalized = dict(data)
    if "source_name" in normalized:
        normalized["source_name"] = str(normalized["source_name"] or "").strip()
    if "platform" in normalized:
        normalized["platform"] = str(normalized["platform"] or "").strip().lower()
    if "source_kind" in normalized:
        normalized["source_kind"] = str(normalized["source_kind"] or "").strip().lower()
    if "collection_method" in normalized:
        normalized["collection_method"] = str(normalized["collection_method"] or "").strip().lower()
    if "entry_value" in normalized:
        normalized["entry_value"] = str(normalized["entry_value"] or "").strip()
    if "trust_tier" in normalized:
        normalized["trust_tier"] = str(normalized["trust_tier"] or "").strip().upper()
    if "notes" in normalized and normalized["notes"] is not None:
        normalized["notes"] = str(normalized["notes"]).strip() or None
    return normalized


def _normalize_slot_payload(data: dict[str, object]) -> dict[str, object]:
    normalized = dict(data)
    if "slot_name" in normalized:
        normalized["slot_name"] = str(normalized["slot_name"] or "").strip()
    if "timezone" in normalized:
        normalized["timezone"] = str(normalized["timezone"] or "").strip()
    if "delivery_target" in normalized:
        normalized["delivery_target"] = str(normalized["delivery_target"] or "").strip()
    if "notes" in normalized and normalized["notes"] is not None:
        normalized["notes"] = str(normalized["notes"]).strip() or None
    return normalized


def _build_source_mutation_response(
    message: str,
    source: FieldSource,
    validation,
) -> schemas.FieldSourceMutationResponse:
    return schemas.FieldSourceMutationResponse(
        message=message,
        source=schemas.FieldSourceOut.model_validate(source),
        validation=schemas.SourceValidationOut.model_validate(
            {
                "overall_status": validation.overall_status,
                "ready_for_activation": validation.ready_for_activation,
                "blockers": validation.blockers,
                "warnings": validation.warnings,
                "suggestions": validation.suggestions,
            }
        ),
    )


def _build_slot_mutation_response(
    message: str,
    slot: ScheduleSlot,
    validation,
) -> schemas.ScheduleSlotMutationResponse:
    return schemas.ScheduleSlotMutationResponse(
        message=message,
        slot=schemas.ScheduleSlotOut.model_validate(slot),
        validation=schemas.SlotValidationOut.model_validate(
            {
                "overall_status": validation.overall_status,
                "ready_for_activation": validation.ready_for_activation,
                "blockers": validation.blockers,
                "warnings": validation.warnings,
                "suggestions": validation.suggestions,
            }
        ),
    )


def _validate_source_payload(source_data: dict[str, object]):
    return validate_source(
        source_name=str(source_data["source_name"]),
        platform=str(source_data["platform"]),
        source_kind=str(source_data["source_kind"]),
        collection_method=str(source_data["collection_method"]),
        entry_value=str(source_data["entry_value"]),
        enabled=bool(source_data["enabled"]),
        trust_tier=str(source_data["trust_tier"]),
        is_experimental=bool(source_data["is_experimental"]),
    )


def _validate_slot_payload(slot_data: dict[str, object]):
    return validate_slot(
        slot_name=str(slot_data["slot_name"]),
        deadline_time=slot_data["deadline_time"],
        timezone=str(slot_data["timezone"]),
        delivery_target=str(slot_data["delivery_target"]),
        collection_window_hours=int(slot_data["collection_window_hours"]),
        collection_cutoff_minutes_before_deadline=int(slot_data["collection_cutoff_minutes_before_deadline"]),
        dedup_lookback_hours=int(slot_data["dedup_lookback_hours"]),
    )


def _build_policy_summary(field: Package) -> schemas.PolicySummaryOut:
    active_content_filters = [
        rule
        for rule in field.content_filters
        if rule.is_active and rule.rule_name.strip() and rule.instruction_text.strip()
    ]
    active_priority_rules = [
        rule
        for rule in field.priority_rules
        if rule.is_active and rule.rule_name.strip() and rule.instruction_text.strip()
    ]
    active_editorial_rules = [
        rule
        for rule in field.editorial_rules
        if rule.is_active and rule.rule_name.strip() and rule.instruction_text.strip()
    ]

    missing_groups: list[str] = []
    warnings: list[str] = []

    if not active_content_filters:
        missing_groups.append("content_filters")
    if not active_priority_rules:
        missing_groups.append("priority_rules")
    if not active_editorial_rules:
        missing_groups.append("editorial_rules")

    has_hard_block = any(rule.severity == "hard_block" for rule in active_content_filters)
    has_examples = any(
        (rule.examples_positive or "").strip() and (rule.examples_negative or "").strip()
        for rule in active_content_filters
    )

    if active_content_filters and not has_hard_block:
        warnings.append("Bộ lọc nội dung hiện chưa có quy tắc hard_block")
    if active_content_filters and not has_examples:
        warnings.append("Bộ lọc nội dung hiện chưa có ví dụ đúng và sai")

    return schemas.PolicySummaryOut(
        content_filters=len(active_content_filters),
        priority_rules=len(active_priority_rules),
        editorial_rules=len(active_editorial_rules),
        missing_groups=missing_groups,
        has_hard_block=has_hard_block,
        has_examples=has_examples,
        warnings=warnings,
    )
