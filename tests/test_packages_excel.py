import asyncio
from pathlib import Path

import openpyxl
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.db import get_db_session
from src.core.models.package import Package
from src.core.models.package_source import PackageSource
from src.main import app as fastapi_app


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    db_url = f"sqlite+aiosqlite:///{tmp_path/'test.db'}"
    engine = create_async_engine(db_url, echo=False, future=True)
    async_session = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield async_session
    await engine.dispose()


@pytest.fixture()
async def client(session_factory):
    # override dependency
    async def _override_db():
        async with session_factory() as session:
            yield session

    app: FastAPI = fastapi_app
    app.dependency_overrides[get_db_session] = _override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


def build_excel(path: Path, rows: list[tuple]) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["STT", "Nội dung gói tin", "Nội dung"])
    for idx, name, desc in rows:
        ws.append([idx, name, desc])
    file_path = path if path.suffix else path / "packages.xlsx"
    file_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(file_path)
    return file_path


@pytest.mark.asyncio
async def test_import_excel_creates_packages(client: AsyncClient, tmp_path: Path):
    file_path = build_excel(tmp_path, [(1, "Gói A", "Mô tả A"), (2, "Gói B", "Mô tả B")])

    response = await client.post("/packages/import-excel", params={"file_path": str(file_path)})
    assert response.status_code == 200
    assert response.json()["imported"] == 2

    resp_list = await client.get("/packages/")
    data = resp_list.json()
    names = {item["name"] for item in data}
    descriptions = {item["description"] for item in data}
    assert names == {"Gói A", "Gói B"}
    assert "Mô tả A" in descriptions
    assert "Mô tả B" in descriptions


@pytest.mark.asyncio
async def test_import_excel_missing_description_errors(client: AsyncClient, tmp_path: Path):
    file_path = build_excel(tmp_path / "invalid.xlsx", [(1, "Gói X", None)])
    response = await client.post("/packages/import-excel", params={"file_path": str(file_path)})
    assert response.status_code == 400
    assert "missing name or description" in response.json()["detail"]


@pytest.mark.asyncio
async def test_import_excel_whitespace_name_errors(client: AsyncClient, tmp_path: Path):
    file_path = build_excel(tmp_path / "invalid2.xlsx", [(1, "   ", "Desc")])
    response = await client.post("/packages/import-excel", params={"file_path": str(file_path)})
    assert response.status_code == 400
    assert "missing name or description" in response.json()["detail"]


@pytest.mark.asyncio
async def test_import_excel_missing_file_errors(client: AsyncClient):
    response = await client.post("/packages/import-excel", params={"file_path": "/tmp/nonexistent.xlsx"})
    assert response.status_code == 400
    assert "not found" in response.json()["detail"]


@pytest.mark.asyncio
async def test_import_excel_upserts_description(client: AsyncClient, tmp_path: Path):
    file_path1 = build_excel(tmp_path / "first.xlsx", [(1, "Gói C", "Mô tả cũ")])
    file_path2 = build_excel(tmp_path / "second.xlsx", [(1, "Gói C", "Mô tả mới")])

    resp1 = await client.post("/packages/import-excel", params={"file_path": str(file_path1)})
    assert resp1.status_code == 200
    assert resp1.json()["imported"] == 1

    resp2 = await client.post("/packages/import-excel", params={"file_path": str(file_path2)})
    assert resp2.status_code == 200
    assert resp2.json()["imported"] == 1

    resp_list = await client.get("/packages/")
    data = resp_list.json()
    assert len(data) == 1
    assert data[0]["description"] == "Mô tả mới"


@pytest.mark.asyncio
async def test_create_and_update_package(client: AsyncClient, session_factory):
    response = await client.post(
        "/packages/",
        json={
            "name": "Gói CRUD",
            "description": "Mô tả gói CRUD",
            "keywords": "crud,package",
            "collect_schedule": "daily",
            "length_requirement": 120,
            "apply_standards": True,
            "is_active": True,
        },
    )
    assert response.status_code == 200
    created = response.json()
    package_id = created["id"]
    assert created["name"] == "Gói CRUD"
    assert created["collect_schedule"] == "daily"
    assert created["length_requirement"] == 120
    assert created["apply_standards"] is True
    assert created["is_active"] is True

    patch_response = await client.patch(
        f"/packages/{package_id}",
        json={
            "collect_schedule": "weekly",
            "length_requirement": 300,
            "apply_standards": False,
            "is_active": False,
        },
    )
    assert patch_response.status_code == 200
    updated = patch_response.json()
    assert updated["id"] == package_id
    assert updated["name"] == "Gói CRUD"
    assert updated["collect_schedule"] == "weekly"
    assert updated["length_requirement"] == 300
    assert updated["apply_standards"] is False
    assert updated["is_active"] is False

    async with session_factory() as session:
        db_package = await session.get(Package, package_id)
        assert db_package is not None
        assert db_package.collect_schedule == "weekly"
        assert db_package.length_requirement == 300
        assert db_package.apply_standards is False
        assert db_package.is_active is False


@pytest.mark.asyncio
async def test_add_update_and_deactivate_package_source(client: AsyncClient, session_factory):
    create_package = await client.post(
        "/packages/",
        json={
            "name": "Gói nguồn",
            "description": "Mô tả nguồn",
        },
    )
    assert create_package.status_code == 200
    package_id = create_package.json()["id"]

    first_source = {
        "source_type": "rss",
        "source_url": "https://example.com/feed",
        "source_name": "Example feed",
        "discovered_by_ai": False,
        "is_active": True,
    }
    resp_add = await client.post(f"/packages/{package_id}/sources", json=first_source)
    assert resp_add.status_code == 200
    added = resp_add.json()
    assert added["package_id"] == package_id
    assert added["source_type"] == "rss"
    assert added["is_active"] is True

    updated_source = {
        "source_type": "twitter",
        "source_url": "https://example.com/feed",
        "source_name": "Updated feed",
        "discovered_by_ai": True,
        "is_active": False,
    }
    resp_upsert = await client.post(f"/packages/{package_id}/sources", json=updated_source)
    assert resp_upsert.status_code == 200
    upserted = resp_upsert.json()
    assert upserted["id"] == added["id"]
    assert upserted["source_type"] == "twitter"
    assert upserted["source_name"] == "Updated feed"
    assert upserted["discovered_by_ai"] is True
    assert upserted["is_active"] is False

    async with session_factory() as session:
        sources = (await session.scalars(select(PackageSource).where(PackageSource.package_id == package_id))).all()
        assert len(sources) == 1
        assert sources[0].source_type == "twitter"
        assert sources[0].source_name == "Updated feed"
        assert sources[0].discovered_by_ai is True
        assert sources[0].is_active is False

    deactivate = await client.patch(f"/packages/{package_id}/sources/{added['id']}/deactivate")
    assert deactivate.status_code == 200
    deactivated = deactivate.json()
    assert deactivated["is_active"] is False

    async with session_factory() as session:
        source = await session.get(PackageSource, added["id"])
    assert source is not None
    assert source.is_active is False


@pytest.mark.asyncio
async def test_upsert_source_preserves_missing_fields(client: AsyncClient, session_factory):
    create_package = await client.post(
        "/packages/",
        json={
            "name": "Gói giữ nguyên",
            "description": "Mô tả giữ nguyên",
        },
    )
    package_id = create_package.json()["id"]
    first_source = {
        "source_type": "rss",
        "source_url": "https://example.com/preserve",
        "source_name": "Preserve",
        "discovered_by_ai": True,
        "is_active": False,
    }
    resp_add = await client.post(f"/packages/{package_id}/sources", json=first_source)
    assert resp_add.status_code == 200

    # Upsert without optional fields should not reset them
    resp_upsert = await client.post(
        f"/packages/{package_id}/sources",
        json={
            "source_type": "rss",
            "source_url": "https://example.com/preserve",
        },
    )
    assert resp_upsert.status_code == 200
    updated = resp_upsert.json()
    assert updated["source_name"] == "Preserve"
    assert updated["discovered_by_ai"] is True
    assert updated["is_active"] is False


@pytest.mark.asyncio
async def test_rejects_invalid_source_type(client: AsyncClient):
    create_package = await client.post(
        "/packages/",
        json={
            "name": "Gói lỗi",
            "description": "Mô tả lỗi",
        },
    )
    assert create_package.status_code == 200
    package_id = create_package.json()["id"]

    response = await client.post(
        f"/packages/{package_id}/sources",
        json={
            "source_type": "invalid",
            "source_url": "https://example.com/invalid",
            "source_name": "Invalid source",
        },
    )
    # Pydantic Literal validation returns 422; service-level guard would return 400
    assert response.status_code in {400, 422}
    detail = response.json().get("detail")
    if isinstance(detail, str):
        assert detail == "invalid source_type"
    else:
        # pydantic error structure
        assert "source_type" in str(detail)


@pytest.mark.asyncio
async def test_duplicate_package_name_returns_conflict(client: AsyncClient):
    payload = {"name": "Gói Trùng", "description": "Mô tả"}
    resp1 = await client.post("/packages/", json=payload)
    assert resp1.status_code == 200
    resp2 = await client.post("/packages/", json=payload)
    assert resp2.status_code == 409
    assert resp2.json()["detail"] == "package name already exists"


@pytest.mark.asyncio
async def test_package_name_is_trimmed_for_uniqueness(client: AsyncClient):
    payload = {"name": "  Gói Trim  ", "description": "Mô tả"}
    resp1 = await client.post("/packages/", json=payload)
    assert resp1.status_code == 200
    resp2 = await client.post("/packages/", json={"name": "Gói Trim", "description": "Khác"})
    assert resp2.status_code == 409
    assert resp2.json()["detail"] == "package name already exists"


@pytest.mark.asyncio
async def test_package_name_whitespace_rejected(client: AsyncClient):
    resp = await client.post("/packages/", json={"name": "   ", "description": "Nope"})
    assert resp.status_code == 400
    assert resp.json()["detail"] == "package name cannot be empty"
