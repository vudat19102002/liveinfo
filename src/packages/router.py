from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.db import get_db_session
from src.packages import schemas, service

router = APIRouter(prefix="/packages", tags=["packages"])


@router.get("/", response_model=list[schemas.PackageOut])
async def list_packages(session: AsyncSession = Depends(get_db_session)) -> list[schemas.PackageOut]:
    packages = await service.list_packages(session)
    return [schemas.PackageOut.model_validate(pkg) for pkg in packages]


@router.post("/import-excel", response_model=schemas.ImportResult)
async def import_excel(
    file_path: str | None = Query(None, description="Đường dẫn file Excel, để trống dùng default"),
    session: AsyncSession = Depends(get_db_session),
) -> schemas.ImportResult:
    imported = await service.import_from_excel(session, file_path)
    return schemas.ImportResult(imported=imported)


@router.post("/", response_model=schemas.PackageOut)
async def create_package(
    payload: schemas.PackageCreate,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.PackageOut:
    package = await service.create_package(session, payload)
    return schemas.PackageOut.model_validate(package)


@router.patch("/{package_id}", response_model=schemas.PackageOut)
async def update_package(
    package_id: int,
    payload: schemas.PackageUpdate,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.PackageOut:
    package = await service.update_package(session, package_id, payload)
    return schemas.PackageOut.model_validate(package)


@router.post("/{package_id}/sources", response_model=schemas.PackageSourceOut)
async def add_or_update_source(
    package_id: int,
    payload: schemas.PackageSourceCreate,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.PackageSourceOut:
    service.validate_source_type(payload.source_type)
    source = await service.add_or_update_source(session, package_id, payload)
    return schemas.PackageSourceOut.model_validate(source)


@router.patch("/{package_id}/sources/{source_id}/deactivate", response_model=schemas.PackageSourceOut)
async def deactivate_source(
    package_id: int,
    source_id: int,
    session: AsyncSession = Depends(get_db_session),
) -> schemas.PackageSourceOut:
    source = await service.deactivate_source(session, package_id, source_id)
    return schemas.PackageSourceOut.model_validate(source)
