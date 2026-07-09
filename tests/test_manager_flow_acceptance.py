from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.config import settings
from src.core.db import Base, get_db_session
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.main import app as fastapi_app
from src.ops import service as ops_service


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'manager-flow.db'}", echo=False, future=True)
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


@pytest.mark.asyncio
async def test_manager_flow_end_to_end_self_service(
    client: AsyncClient,
    session_factory,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    queued_tasks: list[tuple[str, dict[str, object], str]] = []

    def fake_send_task(name: str, args=None, kwargs=None, queue: str | None = None):
        payload = {"args": args or [], "kwargs": kwargs or {}}
        queued_tasks.append((name, payload, queue or ""))
        return SimpleNamespace(id=f"fake-{len(queued_tasks)}")

    monkeypatch.setattr(settings, "cms_output_dir", str(tmp_path / "xml"))
    monkeypatch.setattr(ops_service.celery_app, "send_task", fake_send_task)

    create_resp = await client.post(
        "/fields/",
        json={
            "name": "Phong thuy manager flow",
            "description": "Field nghiem thu self-service",
            "keywords": "phong thuy, tu vi",
            "top_n_per_cycle": 5,
            "minimum_priority_score": 70,
            "collection_window_hours": 24,
            "is_active": True,
            "is_paused": False,
        },
    )
    assert create_resp.status_code == 200
    field = create_resp.json()
    field_id = field["id"]
    assert field["status"] == "inactive"

    setup_resp = await client.get(f"/fields/{field_id}/setup")
    assert setup_resp.status_code == 200
    setup = setup_resp.json()
    assert setup["readiness"]["ready_for_activation"] is False
    assert setup["readiness"]["blockers"]

    source_resp = await client.post(
        f"/fields/{field_id}/sources",
        json={
            "source_name": "RSS chinh",
            "platform": "web",
            "source_kind": "rss",
            "collection_method": "rss_then_crawl",
            "entry_value": "https://example.com/feed.xml",
            "priority": 10,
            "enabled": True,
            "trust_tier": "A",
            "is_experimental": False,
        },
    )
    assert source_resp.status_code == 200

    slot_resp = await client.post(
        f"/fields/{field_id}/slots",
        json={
            "slot_name": "ban_tin_sang",
            "is_active": True,
            "deadline_time": "08:00:00",
            "timezone": "Asia/Ho_Chi_Minh",
            "delivery_target": "sms_xml_feed",
            "requires_manual_review": True,
            "collection_window_hours": 24,
            "collection_cutoff_minutes_before_deadline": 60,
            "dedup_lookback_hours": 24,
        },
    )
    assert slot_resp.status_code == 200

    field_settings_resp = await client.patch(
        f"/fields/{field_id}/policy/field-settings",
        json={
            "minimum_priority_score": 68,
            "top_n_per_cycle": 5,
            "collection_window_hours": 24,
        },
    )
    assert field_settings_resp.status_code == 200

    content_filter_resp = await client.post(
        f"/fields/{field_id}/policy/content-filters",
        json={
            "name": "loc_dung_chu_de",
            "severity": "hard_block",
            "instruction": "Chi giu noi dung dung linh vuc phong thuy, tu vi.",
            "examples_positive": ["xem ngay tot xau"],
            "examples_negative": ["tin tai chinh ngan hang"],
            "enabled": True,
            "order": 1,
        },
    )
    assert content_filter_resp.status_code == 200

    priority_rule_resp = await client.post(
        f"/fields/{field_id}/policy/priority-rules",
        json={
            "name": "uu_tien_bai_dung_chu_de",
            "instruction": "Uu tien bai bam sat phong thuy tu vi.",
            "enabled": True,
            "order": 1,
        },
    )
    assert priority_rule_resp.status_code == 200

    editorial_rule_resp = await client.post(
        f"/fields/{field_id}/policy/editorial-rules",
        json={
            "name": "bien_tap_ngan_gon",
            "instruction": "Bien tap ro rang, ngan gon, khong markdown.",
            "enabled": True,
            "order": 1,
        },
    )
    assert editorial_rule_resp.status_code == 200

    policy_workspace_resp = await client.get(f"/fields/{field_id}/policy/workspace")
    assert policy_workspace_resp.status_code == 200
    policy_workspace = policy_workspace_resp.json()
    assert len(policy_workspace["content_filters"]) == 1
    assert len(policy_workspace["priority_rules"]) == 1
    assert len(policy_workspace["editorial_rules"]) == 1

    setup_ready_resp = await client.get(f"/fields/{field_id}/setup")
    assert setup_ready_resp.status_code == 200
    setup_ready = setup_ready_resp.json()
    assert setup_ready["readiness"]["ready_for_activation"] is True
    assert setup_ready["policy_summary"]["content_filters"] == 1
    assert setup_ready["policy_summary"]["priority_rules"] == 1
    assert setup_ready["policy_summary"]["editorial_rules"] == 1

    activate_resp = await client.post(f"/fields/{field_id}/activate")
    assert activate_resp.status_code == 200
    activated = activate_resp.json()
    assert activated["field"]["status"] == "active"

    readiness_resp = await client.get("/ops/fields/readiness")
    assert readiness_resp.status_code == 200
    readiness_items = readiness_resp.json()["items"]
    current_field = next(item for item in readiness_items if item["field_id"] == field_id)
    assert current_field["ready_for_activation"] is True
    assert current_field["status"] == "active"

    process_resp = await client.post(f"/ops/fields/{field_id}/process")
    assert process_resp.status_code == 200
    process_payload = process_resp.json()
    assert process_payload["message"] == "Đã đưa field vào hàng đợi process"
    assert queued_tasks[-1][0] == "processors.process_package"
    assert queued_tasks[-1][1]["args"] == [field_id]

    async with session_factory() as session:
        raw = RawArticle(
            title="Bai phong thuy can duyet",
            url="https://example.com/bai-phong-thuy-can-duyet",
            raw_content="Noi dung raw",
            published_at=datetime(2026, 4, 7, 8, 0, tzinfo=timezone.utc),
            source="manual",
            source_type="rss",
            package_ids=[field_id],
            metadata_json={},
        )
        session.add(raw)
        await session.commit()
        await session.refresh(raw)

        article = ProcessedArticle(
            raw_article_id=raw.id,
            package_id=field_id,
            summary="Tom tat bai phong thuy",
            edited_content="Noi dung draft bai phong thuy",
            status="pending_review",
            standards_checked=True,
            standards_passed=True,
        )
        session.add(article)
        await session.commit()
        await session.refresh(article)
        article_id = article.id
        assert article.failure_stage is None
        assert article.failure_code is None
        assert article.failure_message is None
        assert article.failed_at is None
        assert article.retryable is False

    pending_resp = await client.get(f"/reviews/pending?field_id={field_id}")
    assert pending_resp.status_code == 200
    pending_items = pending_resp.json()["items"]
    assert len(pending_items) == 1
    assert pending_items[0]["id"] == article_id

    edit_resp = await client.patch(
        f"/reviews/{article_id}/content",
        json={"edited_content": "Noi dung da bien tap va san sang publish"},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["article"]["edited_content"] == "Noi dung da bien tap va san sang publish"

    approve_resp = await client.post(f"/reviews/{article_id}/approve")
    assert approve_resp.status_code == 200
    assert approve_resp.json()["article"]["status"] == "approved"

    approved_resp = await client.get(f"/publishes/approved?field_id={field_id}")
    assert approved_resp.status_code == 200
    approved_items = approved_resp.json()["items"]
    assert len(approved_items) == 1
    assert approved_items[0]["id"] == article_id

    publish_resp = await client.post(f"/publishes/{field_id}/run")
    assert publish_resp.status_code == 200
    publish_payload = publish_resp.json()
    assert publish_payload["message"] == "Đã publish thành công"
    assert publish_payload["result"]["published"] == 1
    assert publish_payload["result"]["files"] == 1

    queue_resp = await client.get("/ops/queue-overview")
    assert queue_resp.status_code == 200
    queue_items = queue_resp.json()["items"]
    field_queue = next(item for item in queue_items if item["field_id"] == field_id)
    assert field_queue["pending_review"] == 0
    assert field_queue["approved"] == 0
    assert field_queue["published"] == 1

    ops_publish_resp = await client.post(f"/ops/fields/{field_id}/publish")
    assert ops_publish_resp.status_code == 200
    ops_publish_payload = ops_publish_resp.json()
    assert ops_publish_payload["message"] == "Đã đưa field vào hàng đợi publish"
    assert queued_tasks[-1][0] == "publishers.publish_package_approved"
    assert queued_tasks[-1][1]["args"] == [field_id]

    xml_files = list((tmp_path / "xml").glob(f"package_{field_id}_*.xml"))
    assert len(xml_files) == 1
