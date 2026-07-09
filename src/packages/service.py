from __future__ import annotations

from typing import Sequence

import openpyxl
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.package import Package
from src.core.models.package_source import PackageSource
from src.packages import schemas

DEFAULT_EXCEL_PATH = "/Users/rolex1509/Library/CloudStorage/OneDrive-Mobifone/LiveInfo/yeu cau.xlsx"


async def create_package(session: AsyncSession, payload: schemas.PackageCreate) -> Package:
    data = payload.model_dump()
    data["name"] = data["name"].strip()
    if not data["name"]:
        raise HTTPException(status_code=400, detail="package name cannot be empty")
    package = Package(**data)
    session.add(package)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="package name already exists")
    await session.refresh(package)
    return package


async def upsert_package_by_name(session: AsyncSession, name: str, description: str) -> tuple[Package, bool]:
    name = name.strip()
    description = description.strip()
    if not name or not description:
        raise HTTPException(status_code=400, detail="package name cannot be empty")
    package: Package | None = await session.scalar(select(Package).where(Package.name == name))
    if package is None:
        package = Package(name=name, description=description)
        session.add(package)
        await session.flush()
        return package, True

    package.description = description
    return package, False


async def update_package(session: AsyncSession, package_id: int, payload: schemas.PackageUpdate) -> Package:
    package = await session.get(Package, package_id)
    if package is None:
        raise HTTPException(status_code=404, detail="package not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(package, field, value)

    await session.commit()
    await session.refresh(package)
    return package


def validate_source_type(source_type: str) -> None:
    if source_type not in schemas.ALLOWED_SOURCE_TYPES:
        raise HTTPException(status_code=400, detail="invalid source_type")


async def upsert_source(
    session: AsyncSession,
    package_id: int,
    payload: schemas.PackageSourceCreate,
) -> tuple[PackageSource, bool]:
    validate_source_type(str(payload.source_type))
    package = await session.get(Package, package_id)
    if package is None:
        raise HTTPException(status_code=404, detail="package not found")

    existing: PackageSource | None = await session.scalar(
        select(PackageSource).where(
            PackageSource.package_id == package_id,
            PackageSource.source_url == payload.source_url,
        )
    )
    created = existing is None
    if created:
        source_data = payload.model_dump()
        source = PackageSource(package_id=package_id, **source_data)
        session.add(source)
        await session.flush()
    else:
        source = existing
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(source, field, value)

    return source, created


async def add_or_update_source(
    session: AsyncSession,
    package_id: int,
    payload: schemas.PackageSourceCreate,
) -> PackageSource:
    source, _ = await upsert_source(session, package_id, payload)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="source already exists")
    await session.refresh(source)
    return source


async def deactivate_source(session: AsyncSession, package_id: int, source_id: int) -> PackageSource:
    source = await session.get(PackageSource, source_id)
    if source is None or source.package_id != package_id:
        raise HTTPException(status_code=404, detail="source not found")

    source.is_active = False
    await session.commit()
    await session.refresh(source)
    return source


async def import_from_excel(session: AsyncSession, file_path: str | None = None) -> int:
    """Import packages from Excel and upsert by name.

    Columns expected: STT, "Nội dung gói tin", "Nội dung".
    """

    path = file_path or DEFAULT_EXCEL_PATH
    try:
        workbook = openpyxl.load_workbook(path)
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="excel file not found")
    except Exception as exc:  # openpyxl invalid file
        raise HTTPException(status_code=400, detail=f"failed to read excel: {exc}") from exc

    sheet = workbook.active
    imported = 0

    for idx, row in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        if row is None:
            continue
        _, name, description = (row + (None, None, None))[:3]
        name = "" if name is None else str(name).strip()
        description = "" if description is None else str(description).strip()
        if not name or not description:
            raise HTTPException(status_code=400, detail=f"missing name or description at row {idx}")
        await upsert_package_by_name(session, name, description)
        imported += 1

    await session.commit()
    return imported


async def list_packages(session: AsyncSession) -> Sequence[Package]:
    result = await session.scalars(select(Package).order_by(Package.id))
    return result.all()
