from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.core.models.content_filter import ContentFilter
from src.core.models.package import Package
from src.core.models.priority_rule import PriorityRule
from src.core.models.editorial_rule import EditorialRule
from src.core.models.raw_article import RawArticle
from src.main import app as fastapi_app


VALID_POLICY_YAML = """
version: 1
field:
  name: "Phong thủy – Tử vi"
  code: "phong_thuy_tu_vi"
  description: "Nội dung về phong thủy, tử vi, vận mệnh, tuổi, cung mệnh và các thông tin tham khảo liên quan."
  collection_window_hours: 24
  top_n_per_cycle: 5
  minimum_priority_score: 70
content_filters:
  - name: "chi_giu_dung_chu_de"
    severity: "hard_block"
    enabled: true
    order: 1
    instruction: "Chỉ giữ nội dung liên quan phong thủy, tử vi."
    examples_positive: ["Tử vi hôm nay"]
    examples_negative: ["Tin doanh nghiệp"]
priority_rules:
  - name: "uu_tien_dung_chu_de"
    enabled: true
    order: 1
    instruction: "Ưu tiên nội dung bám sát chủ đề."
editorial_rules:
  - name: "plain_text_only"
    enabled: true
    order: 1
    instruction: "Không dùng markdown."
"""


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'policy.db'}", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    yield session_factory
    await engine.dispose()


@pytest.fixture()
async def client(session_factory):
    async def _override_db():
        async with session_factory() as db_session:
            yield db_session

    app: FastAPI = fastapi_app
    app.dependency_overrides[get_db_session] = _override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _seed_field(session_factory) -> int:
    async with session_factory() as session:
        package = Package(name="Field A", description="Mo ta cu")
        session.add(package)
        await session.commit()
        await session.refresh(package)
        return package.id


@pytest.mark.asyncio
async def test_validate_policy_yaml_returns_normalized_payload(client: AsyncClient) -> None:
    response = await client.post("/fields/1/policy/validate", json={"yaml_text": VALID_POLICY_YAML})
    assert response.status_code == 200
    payload = response.json()
    assert payload["valid"] is True
    assert payload["errors"] == []
    assert payload["normalized"]["field"]["name"] == "Phong thủy – Tử vi"
    assert payload["normalized"]["content_filters"][0]["severity"] == "hard_block"


@pytest.mark.asyncio
async def test_import_export_and_preview_policy(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field(session_factory)

    import_response = await client.post(f"/fields/{field_id}/policy/import", json={"yaml_text": VALID_POLICY_YAML})
    assert import_response.status_code == 200
    assert import_response.json()["imported"] is True

    export_response = await client.get(f"/fields/{field_id}/policy/export")
    assert export_response.status_code == 200
    exported_yaml = export_response.json()["yaml_text"]
    assert "Phong thủy – Tử vi" in exported_yaml
    assert "plain_text_only" in exported_yaml

    preview_response = await client.get(f"/fields/{field_id}/policy/compiled-preview")
    assert preview_response.status_code == 200
    preview = preview_response.json()
    assert "chi_giu_dung_chu_de" in preview["filter_prompt"]
    assert "Neu bai viet ngoai linh vuc thi phai tra ve hard_block" in preview["filter_prompt"]
    assert "uu_tien_dung_chu_de" in preview["priority_prompt"]
    assert "plain_text_only" in preview["editorial_prompt"]

    async with session_factory() as session:
        package = await session.get(Package, field_id)
        assert package is not None
        assert package.name == "Phong thủy – Tử vi"
        assert package.minimum_priority_score == 70
        assert len((await session.scalars(select(ContentFilter))).all()) == 1
        assert len((await session.scalars(select(PriorityRule))).all()) == 1
        assert len((await session.scalars(select(EditorialRule))).all()) == 1


class StubPolicyClaudeClient:
    async def evaluate_content_filters(self, **_kwargs):
        return {"status": "soft_warning", "reason": "Need review", "matched_rules": ["chi_giu_dung_chu_de"]}

    async def edit(self, **kwargs):
        return f"EDITED::{kwargs['title']}"


@pytest.mark.asyncio
async def test_policy_test_endpoint_uses_runtime_bundles(client: AsyncClient, session_factory, monkeypatch) -> None:
    import src.policies.service as policy_service

    field_id = await _seed_field(session_factory)
    response = await client.post(f"/fields/{field_id}/policy/import", json={"yaml_text": VALID_POLICY_YAML})
    assert response.status_code == 200

    monkeypatch.setattr(policy_service, "build_ai_client", lambda **_kwargs: StubPolicyClaudeClient())

    test_response = await client.post(
        f"/fields/{field_id}/policy/test",
        json={"title": "Tử vi hôm nay", "content": "Nội dung tử vi tham khảo cho ngày mới."},
    )
    assert test_response.status_code == 200
    payload = test_response.json()
    assert payload["filter_status"] == "soft_warning"
    assert payload["matched_rules"] == ["chi_giu_dung_chu_de"]
    assert payload["priority_score"] >= 70
    assert payload["meets_threshold"] is True
    assert payload["editorial_preview"] == "EDITED::Tử vi hôm nay"


@pytest.mark.asyncio
async def test_policy_test_endpoint_accepts_raw_article_id(client: AsyncClient, session_factory, monkeypatch) -> None:
    import src.policies.service as policy_service

    field_id = await _seed_field(session_factory)
    response = await client.post(f"/fields/{field_id}/policy/import", json={"yaml_text": VALID_POLICY_YAML})
    assert response.status_code == 200

    async with session_factory() as session:
        article = RawArticle(
            title="Tử vi tuổi Tý",
            url="https://example.com/tu-vi-tuoi-ty",
            raw_content="Nội dung tử vi tuổi Tý",
            normalized_text="Nội dung tử vi tuổi Tý",
            source="manual",
            source_type="rss",
            package_ids=[field_id],
            metadata_json={},
        )
        session.add(article)
        await session.commit()
        await session.refresh(article)
        article_id = article.id

    monkeypatch.setattr(policy_service, "build_ai_client", lambda **_kwargs: StubPolicyClaudeClient())

    test_response = await client.post(
        f"/fields/{field_id}/policy/test",
        json={"raw_article_id": article_id},
    )
    assert test_response.status_code == 200
    payload = test_response.json()
    assert payload["title"] == "Tử vi tuổi Tý"


@pytest.mark.asyncio
async def test_policy_workspace_returns_field_settings_and_rules(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field(session_factory)
    response = await client.post(f"/fields/{field_id}/policy/import", json={"yaml_text": VALID_POLICY_YAML})
    assert response.status_code == 200

    workspace = await client.get(f"/fields/{field_id}/policy/workspace")
    assert workspace.status_code == 200
    payload = workspace.json()
    assert payload["field_settings"] == {
        "collection_window_hours": 24,
        "top_n_per_cycle": 5,
        "minimum_priority_score": 70,
    }
    assert len(payload["content_filters"]) == 1
    assert len(payload["priority_rules"]) == 1
    assert len(payload["editorial_rules"]) == 1
    assert payload["summary"]["content_filters"] == 1
    assert payload["summary"]["has_hard_block"] is True


@pytest.mark.asyncio
async def test_policy_workspace_updates_field_settings(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field(session_factory)

    response = await client.patch(
        f"/fields/{field_id}/policy/field-settings",
        json={
            "collection_window_hours": 12,
            "top_n_per_cycle": 3,
            "minimum_priority_score": 80,
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["message"] == "Đã cập nhật thiết lập policy"
    assert payload["field_settings"] == {
        "collection_window_hours": 12,
        "top_n_per_cycle": 3,
        "minimum_priority_score": 80,
    }


@pytest.mark.asyncio
async def test_content_filter_rule_crud_works(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field(session_factory)

    create_response = await client.post(
        f"/fields/{field_id}/policy/content-filters",
        json={
            "name": "loc_moi",
            "severity": "soft_warning",
            "enabled": True,
            "order": 2,
            "instruction": "Can xem lai bai mo ho",
            "examples_positive": ["Tu vi hom nay"],
            "examples_negative": ["Tin doanh nghiep"],
        },
    )
    assert create_response.status_code == 200
    created = create_response.json()["rule"]
    assert created["name"] == "loc_moi"

    update_response = await client.patch(
        f"/fields/{field_id}/policy/content-filters/{created['id']}",
        json={"enabled": False, "severity": "hard_block"},
    )
    assert update_response.status_code == 200
    updated = update_response.json()["rule"]
    assert updated["enabled"] is False
    assert updated["severity"] == "hard_block"

    delete_response = await client.delete(f"/fields/{field_id}/policy/content-filters/{created['id']}")
    assert delete_response.status_code == 200
    assert delete_response.json()["message"] == "Đã xóa rule"


@pytest.mark.asyncio
async def test_priority_rule_crud_works(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field(session_factory)

    create_response = await client.post(
        f"/fields/{field_id}/policy/priority-rules",
        json={
            "name": "uu_tien_moi",
            "enabled": True,
            "order": 1,
            "instruction": "Uu tien bai sat chu de",
        },
    )
    assert create_response.status_code == 200
    created = create_response.json()["rule"]
    assert created["name"] == "uu_tien_moi"

    update_response = await client.patch(
        f"/fields/{field_id}/policy/priority-rules/{created['id']}",
        json={"enabled": False, "instruction": "Da sua"},
    )
    assert update_response.status_code == 200
    updated = update_response.json()["rule"]
    assert updated["enabled"] is False
    assert updated["instruction"] == "Da sua"

    delete_response = await client.delete(f"/fields/{field_id}/policy/priority-rules/{created['id']}")
    assert delete_response.status_code == 200


@pytest.mark.asyncio
async def test_editorial_rule_crud_works(client: AsyncClient, session_factory) -> None:
    field_id = await _seed_field(session_factory)

    create_response = await client.post(
        f"/fields/{field_id}/policy/editorial-rules",
        json={
            "name": "bien_tap_moi",
            "enabled": True,
            "order": 1,
            "instruction": "Viet gon ro rang",
        },
    )
    assert create_response.status_code == 200
    created = create_response.json()["rule"]
    assert created["name"] == "bien_tap_moi"

    update_response = await client.patch(
        f"/fields/{field_id}/policy/editorial-rules/{created['id']}",
        json={"enabled": False, "instruction": "Da sua bien tap"},
    )
    assert update_response.status_code == 200
    updated = update_response.json()["rule"]
    assert updated["enabled"] is False
    assert updated["instruction"] == "Da sua bien tap"

    delete_response = await client.delete(f"/fields/{field_id}/policy/editorial-rules/{created['id']}")
    assert delete_response.status_code == 200
