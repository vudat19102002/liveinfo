from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.db import get_db_session
from src.fields import schemas, service
from src.policies import schemas as policy_schemas
from src.policies import service as policy_service

router = APIRouter(prefix="/fields", tags=["fields"])


@router.get("/", response_model=list[schemas.FieldOut])
async def list_fields(session: AsyncSession = Depends(get_db_session)) -> list[schemas.FieldOut]:
    fields = await service.list_fields(session)
    return [schemas.FieldOut.model_validate(item) for item in fields]


@router.post("/", response_model=schemas.FieldOut)
async def create_field(
    payload: schemas.FieldCreate,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldOut:
    field = await service.create_field(session, payload)
    return schemas.FieldOut.model_validate(field)


@router.patch("/{field_id}", response_model=schemas.FieldOut)
async def update_field(
    field_id: int,
    payload: schemas.FieldUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldOut:
    field = await service.update_field(session, field_id, payload)
    return schemas.FieldOut.model_validate(field)


@router.get("/{field_id}/setup", response_model=schemas.FieldSetupWorkspace)
async def get_field_setup(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldSetupWorkspace:
    return await service.get_field_setup(session, field_id)


@router.get("/{field_id}/sources", response_model=schemas.FieldSourceListResponse)
async def list_field_sources(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldSourceListResponse:
    sources = await service.list_field_sources(session, field_id)
    return schemas.FieldSourceListResponse(
        sources=[schemas.FieldSourceOut.model_validate(item) for item in sources]
    )


@router.post("/{field_id}/sources", response_model=schemas.FieldSourceMutationResponse)
async def create_field_source(
    field_id: int,
    payload: schemas.FieldSourceCreate,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldSourceMutationResponse | JSONResponse:
    try:
        return await service.create_field_source(session, field_id, payload)
    except HTTPException as exc:
        if exc.status_code == 400 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=400, content=exc.detail)
        raise


@router.patch("/{field_id}/sources/{source_id}", response_model=schemas.FieldSourceMutationResponse)
async def update_field_source(
    field_id: int,
    source_id: int,
    payload: schemas.FieldSourceUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldSourceMutationResponse | JSONResponse:
    try:
        return await service.update_field_source(session, field_id, source_id, payload)
    except HTTPException as exc:
        if exc.status_code == 400 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=400, content=exc.detail)
        raise


@router.delete("/{field_id}/sources/{source_id}", response_model=schemas.FieldSourceDeleteResponse)
async def delete_field_source(
    field_id: int,
    source_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldSourceDeleteResponse:
    return await service.delete_field_source(session, field_id, source_id)


@router.get("/{field_id}/slots", response_model=schemas.ScheduleSlotListResponse)
async def list_schedule_slots(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.ScheduleSlotListResponse:
    slots = await service.list_schedule_slots(session, field_id)
    return schemas.ScheduleSlotListResponse(
        slots=[schemas.ScheduleSlotOut.model_validate(item) for item in slots]
    )


@router.post("/{field_id}/slots", response_model=schemas.ScheduleSlotMutationResponse)
async def create_schedule_slot(
    field_id: int,
    payload: schemas.ScheduleSlotCreate,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.ScheduleSlotMutationResponse | JSONResponse:
    try:
        return await service.create_schedule_slot(session, field_id, payload)
    except HTTPException as exc:
        if exc.status_code == 400 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=400, content=exc.detail)
        raise


@router.patch("/{field_id}/slots/{slot_id}", response_model=schemas.ScheduleSlotMutationResponse)
async def update_schedule_slot(
    field_id: int,
    slot_id: int,
    payload: schemas.ScheduleSlotUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.ScheduleSlotMutationResponse | JSONResponse:
    try:
        return await service.update_schedule_slot(session, field_id, slot_id, payload)
    except HTTPException as exc:
        if exc.status_code == 400 and isinstance(exc.detail, dict):
            return JSONResponse(status_code=400, content=exc.detail)
        raise


@router.delete("/{field_id}/slots/{slot_id}", response_model=schemas.ScheduleSlotDeleteResponse)
async def delete_schedule_slot(
    field_id: int,
    slot_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.ScheduleSlotDeleteResponse:
    return await service.delete_schedule_slot(session, field_id, slot_id)


@router.post("/{field_id}/activate", response_model=schemas.FieldActionResponse)
async def activate_field(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldActionResponse | JSONResponse:
    result = await service.activate_field(session, field_id)
    if result.ready_for_activation is False:
        return JSONResponse(status_code=400, content=result.model_dump(mode="json", exclude_none=True))
    return result


@router.post("/{field_id}/pause", response_model=schemas.FieldActionResponse)
async def pause_field(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldActionResponse:
    return await service.pause_field(session, field_id)


@router.post("/import-excel", response_model=schemas.FieldImportResult)
async def import_excel(
    file_path: str | None = Query(None, description="Đường dẫn file Excel, để trống dùng default"),
    session: AsyncSession = Depends(get_db_session),
) -> schemas.FieldImportResult:
    return await service.import_from_excel(session, file_path)


@router.post("/{field_id}/policy/validate", response_model=policy_schemas.PolicyValidateResponse)
async def validate_policy(
    field_id: int,
    payload: policy_schemas.PolicyValidateRequest,
) -> policy_schemas.PolicyValidateResponse:
    _ = field_id
    return policy_service.validate_policy_yaml(payload.yaml_text)


@router.post("/{field_id}/policy/import", response_model=policy_schemas.PolicyImportResponse)
async def import_policy(
    field_id: int,
    payload: policy_schemas.PolicyValidateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.PolicyImportResponse:
    return await policy_service.import_policy_yaml(session, field_id=field_id, yaml_text=payload.yaml_text)


@router.get("/{field_id}/policy/export", response_model=policy_schemas.PolicyExportResponse)
async def export_policy(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.PolicyExportResponse:
    return await policy_service.export_policy_yaml(session, field_id=field_id)


@router.get("/{field_id}/policy/compiled-preview", response_model=policy_schemas.PolicyCompiledPreviewResponse)
async def compiled_policy_preview(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.PolicyCompiledPreviewResponse:
    return await policy_service.compiled_policy_preview(session, field_id=field_id)


@router.get("/{field_id}/policy/workspace", response_model=policy_schemas.PolicyWorkspaceResponse)
async def get_policy_workspace(
    field_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.PolicyWorkspaceResponse:
    return await policy_service.get_policy_workspace(session, field_id=field_id)


@router.patch("/{field_id}/policy/field-settings", response_model=policy_schemas.PolicyFieldSettingsMutationResponse)
async def update_policy_field_settings(
    field_id: int,
    payload: policy_schemas.PolicyFieldSettingsUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.PolicyFieldSettingsMutationResponse:
    return await policy_service.update_policy_field_settings(session, field_id=field_id, payload=payload)


@router.post("/{field_id}/policy/content-filters", response_model=policy_schemas.ContentFilterRuleMutationResponse)
async def create_content_filter_rule(
    field_id: int,
    payload: policy_schemas.ContentFilterRuleCreate,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.ContentFilterRuleMutationResponse:
    return await policy_service.create_content_filter_rule(session, field_id=field_id, payload=payload)


@router.patch(
    "/{field_id}/policy/content-filters/{rule_id}",
    response_model=policy_schemas.ContentFilterRuleMutationResponse,
)
async def update_content_filter_rule(
    field_id: int,
    rule_id: int,
    payload: policy_schemas.ContentFilterRuleUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.ContentFilterRuleMutationResponse:
    return await policy_service.update_content_filter_rule(session, field_id=field_id, rule_id=rule_id, payload=payload)


@router.delete("/{field_id}/policy/content-filters/{rule_id}", response_model=policy_schemas.PolicyRuleDeleteResponse)
async def delete_content_filter_rule(
    field_id: int,
    rule_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.PolicyRuleDeleteResponse:
    return await policy_service.delete_content_filter_rule(session, field_id=field_id, rule_id=rule_id)


@router.post("/{field_id}/policy/priority-rules", response_model=policy_schemas.SimpleRuleMutationResponse)
async def create_priority_rule(
    field_id: int,
    payload: policy_schemas.SimpleRuleCreate,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.SimpleRuleMutationResponse:
    return await policy_service.create_priority_rule(session, field_id=field_id, payload=payload)


@router.patch("/{field_id}/policy/priority-rules/{rule_id}", response_model=policy_schemas.SimpleRuleMutationResponse)
async def update_priority_rule(
    field_id: int,
    rule_id: int,
    payload: policy_schemas.SimpleRuleUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.SimpleRuleMutationResponse:
    return await policy_service.update_priority_rule(session, field_id=field_id, rule_id=rule_id, payload=payload)


@router.delete("/{field_id}/policy/priority-rules/{rule_id}", response_model=policy_schemas.PolicyRuleDeleteResponse)
async def delete_priority_rule(
    field_id: int,
    rule_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.PolicyRuleDeleteResponse:
    return await policy_service.delete_priority_rule(session, field_id=field_id, rule_id=rule_id)


@router.post("/{field_id}/policy/editorial-rules", response_model=policy_schemas.SimpleRuleMutationResponse)
async def create_editorial_rule(
    field_id: int,
    payload: policy_schemas.SimpleRuleCreate,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.SimpleRuleMutationResponse:
    return await policy_service.create_editorial_rule(session, field_id=field_id, payload=payload)


@router.patch("/{field_id}/policy/editorial-rules/{rule_id}", response_model=policy_schemas.SimpleRuleMutationResponse)
async def update_editorial_rule(
    field_id: int,
    rule_id: int,
    payload: policy_schemas.SimpleRuleUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.SimpleRuleMutationResponse:
    return await policy_service.update_editorial_rule(session, field_id=field_id, rule_id=rule_id, payload=payload)


@router.delete("/{field_id}/policy/editorial-rules/{rule_id}", response_model=policy_schemas.PolicyRuleDeleteResponse)
async def delete_editorial_rule(
    field_id: int,
    rule_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.PolicyRuleDeleteResponse:
    return await policy_service.delete_editorial_rule(session, field_id=field_id, rule_id=rule_id)


@router.post("/{field_id}/policy/test", response_model=policy_schemas.PolicyTestResponse)
async def test_policy(
    field_id: int,
    payload: policy_schemas.PolicyTestRequest,
    session: AsyncSession = Depends(get_db_session),
) -> policy_schemas.PolicyTestResponse:
    return await policy_service.test_policy(session, field_id=field_id, payload=payload)
