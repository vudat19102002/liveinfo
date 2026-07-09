from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.db import get_db_session
from src.settings import service

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingUpdate(BaseModel):
    value: str


@router.get("/")
async def list_settings(session: AsyncSession = Depends(get_db_session)) -> list[dict]:
    return await service.get_all_settings(session)


@router.get("/by-category")
async def list_settings_by_category(session: AsyncSession = Depends(get_db_session)) -> dict:
    return await service.get_settings_by_category(session)


@router.patch("/{key}")
async def update_setting(
    key: str,
    payload: SettingUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    try:
        row = await service.upsert_setting(session, key, payload.value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {
        "key": row.key,
        "value": row.value,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.delete("/{key}/reset")
async def reset_setting(
    key: str,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    try:
        await service.reset_setting_to_env(session, key)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"key": key, "reset": True}


@router.get("/audit/log")
async def get_audit_log(
    key: str | None = None,
    limit: int = 50,
    session: AsyncSession = Depends(get_db_session),
) -> list[dict]:
    rows = await service.get_audit_log(session, key=key, limit=limit)
    return [
        {
            "id": r.id,
            "key": r.key,
            "old_value": r.old_value,
            "new_value": r.new_value,
            "changed_at": r.changed_at.isoformat(),
        }
        for r in rows
    ]
