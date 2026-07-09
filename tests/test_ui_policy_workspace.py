from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base, get_db_session
from src.core.models.content_filter import ContentFilter
from src.core.models.editorial_rule import EditorialRule
from src.core.models.package import Package
from src.core.models.priority_rule import PriorityRule
from src.main import app as fastapi_app


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture()
async def session_factory(tmp_path: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'ui_policy.db'}", echo=False, future=True)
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


async def _seed_policy_workspace(session_factory) -> tuple[int, int, int, int]:
    async with session_factory() as session:
        field = Package(name="Policy Field", description="Field for policy UI", is_active=False, is_paused=False)
        session.add(field)
        await session.commit()
        await session.refresh(field)

        content_filter = ContentFilter(
            package_id=field.id,
            rule_name="chan_tin_rac",
            severity="hard_block",
            instruction_text="Cam bai rac",
            examples_positive="Tu vi hom nay",
            examples_negative="Tin cuop giet",
            is_active=True,
            sort_order=1,
        )
        priority_rule = PriorityRule(
            package_id=field.id,
            rule_name="uu_tien_dung_chu_de",
            instruction_text="Uu tien bai sat chu de",
            is_active=True,
            sort_order=1,
        )
        editorial_rule = EditorialRule(
            package_id=field.id,
            rule_name="bien_tap_trung_tinh",
            instruction_text="Viet ngan gon trung tinh",
            is_active=True,
            sort_order=1,
        )
        session.add_all([content_filter, priority_rule, editorial_rule])
        await session.commit()
        await session.refresh(content_filter)
        await session.refresh(priority_rule)
        await session.refresh(editorial_rule)
        return field.id, content_filter.id, priority_rule.id, editorial_rule.id


async def _seed_empty_policy_workspace(session_factory) -> int:
    async with session_factory() as session:
        field = Package(name="Empty Policy Field", description="Field without rules", is_active=False, is_paused=False)
        session.add(field)
        await session.commit()
        await session.refresh(field)
        return field.id


@pytest.mark.asyncio
async def test_ui_policy_workspace_page_renders_shell(client: AsyncClient, session_factory) -> None:
    field_id, _, _, _ = await _seed_policy_workspace(session_factory)

    response = await client.get(f"/ui/fields/{field_id}/policy")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "Không gian Cấu hình AI" in body
    assert "Policy Field" in body
    assert "Tổng quan Policy" in body
    assert "Content Filters" in body
    assert "Priority Rules" in body
    assert "Editorial Rules" in body
    assert "+ Thêm Rule" in body
    assert "chan_tin_rac" in body
    assert "uu_tien_dung_chu_de" in body
    assert "bien_tap_trung_tinh" in body
    assert 'href="/ui/fields"' in body
    assert "Quay lại Danh mục Field" in body


@pytest.mark.asyncio
async def test_ui_policy_workspace_page_renders_empty_states_for_all_rule_sections(
    client: AsyncClient, session_factory
) -> None:
    field_id = await _seed_empty_policy_workspace(session_factory)

    response = await client.get(f"/ui/fields/{field_id}/policy")

    assert response.status_code == 200
    body = response.text
    assert body.count('Chưa có quy tắc nào. Hãy bấm "+ Thêm Rule" để bắt đầu.') == 3


@pytest.mark.asyncio
async def test_ui_policy_new_form_partials_render_expected_fields(client: AsyncClient, session_factory) -> None:
    field_id, _, _, _ = await _seed_policy_workspace(session_factory)

    content_filter = await client.get(f"/ui/partials/fields/{field_id}/policy/content-filters/new")
    priority = await client.get(f"/ui/partials/fields/{field_id}/policy/priority-rules/new")
    editorial = await client.get(f"/ui/partials/fields/{field_id}/policy/editorial-rules/new")

    assert content_filter.status_code == 200
    assert 'name="name"' in content_filter.text
    assert 'name="severity"' in content_filter.text
    assert 'name="instruction"' in content_filter.text
    assert 'name="examples_positive"' in content_filter.text
    assert 'name="examples_negative"' in content_filter.text
    assert f'hx-post="/ui/partials/fields/{field_id}/policy/content-filters"' in content_filter.text

    assert priority.status_code == 200
    assert 'name="name"' in priority.text
    assert 'name="order"' in priority.text
    assert 'name="instruction"' in priority.text
    assert f'hx-post="/ui/partials/fields/{field_id}/policy/priority-rules"' in priority.text

    assert editorial.status_code == 200
    assert 'name="name"' in editorial.text
    assert 'name="order"' in editorial.text
    assert 'name="instruction"' in editorial.text
    assert f'hx-post="/ui/partials/fields/{field_id}/policy/editorial-rules"' in editorial.text


@pytest.mark.asyncio
async def test_ui_policy_edit_form_partials_render_prefilled_values(client: AsyncClient, session_factory) -> None:
    field_id, content_filter_id, priority_rule_id, editorial_rule_id = await _seed_policy_workspace(session_factory)

    content_filter = await client.get(
        f"/ui/partials/fields/{field_id}/policy/content-filters/{content_filter_id}/edit"
    )
    priority = await client.get(
        f"/ui/partials/fields/{field_id}/policy/priority-rules/{priority_rule_id}/edit"
    )
    editorial = await client.get(
        f"/ui/partials/fields/{field_id}/policy/editorial-rules/{editorial_rule_id}/edit"
    )

    assert content_filter.status_code == 200
    assert "chan_tin_rac" in content_filter.text
    assert "Cam bai rac" in content_filter.text
    assert f'hx-patch="/ui/partials/fields/{field_id}/policy/content-filters/{content_filter_id}"' in content_filter.text
    assert f'hx-get="/ui/partials/fields/{field_id}/policy/content-filters/{content_filter_id}"' in content_filter.text

    assert priority.status_code == 200
    assert "uu_tien_dung_chu_de" in priority.text
    assert "Uu tien bai sat chu de" in priority.text
    assert f'hx-patch="/ui/partials/fields/{field_id}/policy/priority-rules/{priority_rule_id}"' in priority.text
    assert f'hx-get="/ui/partials/fields/{field_id}/policy/priority-rules/{priority_rule_id}"' in priority.text

    assert editorial.status_code == 200
    assert "bien_tap_trung_tinh" in editorial.text
    assert "Viet ngan gon trung tinh" in editorial.text
    assert f'hx-patch="/ui/partials/fields/{field_id}/policy/editorial-rules/{editorial_rule_id}"' in editorial.text
    assert f'hx-get="/ui/partials/fields/{field_id}/policy/editorial-rules/{editorial_rule_id}"' in editorial.text


@pytest.mark.asyncio
async def test_ui_policy_create_content_filter_returns_snapshot_oob_refresh(client: AsyncClient, session_factory) -> None:
    field_id, _, _, _ = await _seed_policy_workspace(session_factory)

    response = await client.post(
        f"/ui/partials/fields/{field_id}/policy/content-filters",
        content=(
            "name=loc_moi&severity=soft_warning&enabled=true&order=2&instruction=Can+xem+lai"
            "&examples_positive=Vi+du+tot&examples_negative=Vi+du+xau"
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "loc_moi" in body
    assert 'hx-swap-oob=' in body
    assert 'policy-snapshot-panel' in body
    assert 'policy-content-filters-section' in body


@pytest.mark.asyncio
async def test_ui_policy_update_priority_rule_returns_updated_row_and_snapshot_oob(client: AsyncClient, session_factory) -> None:
    field_id, _, priority_rule_id, _ = await _seed_policy_workspace(session_factory)

    response = await client.patch(
        f"/ui/partials/fields/{field_id}/policy/priority-rules/{priority_rule_id}",
        content="name=uu_tien_cap_nhat&enabled=false&order=2&instruction=Da+sua+uu+tien",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert "uu_tien_cap_nhat" in body
    assert "Da sua uu tien" in body
    assert 'policy-snapshot-panel' in body
    assert 'hx-swap-oob=' in body


@pytest.mark.asyncio
async def test_ui_policy_delete_editorial_rule_returns_snapshot_oob(client: AsyncClient, session_factory) -> None:
    field_id, _, _, editorial_rule_id = await _seed_policy_workspace(session_factory)

    response = await client.delete(f"/ui/partials/fields/{field_id}/policy/editorial-rules/{editorial_rule_id}")

    assert response.status_code == 200
    assert 'policy-snapshot-panel' in response.text
    assert 'hx-swap-oob=' in response.text


@pytest.mark.asyncio
async def test_ui_policy_invalid_numeric_input_rerenders_form(client: AsyncClient, session_factory) -> None:
    field_id, _, _, _ = await _seed_policy_workspace(session_factory)

    response = await client.post(
        f"/ui/partials/fields/{field_id}/policy/priority-rules",
        content="name=uu_tien_moi&enabled=true&order=abc&instruction=Noi+dung+moi",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )

    assert response.status_code == 200
    body = response.text
    assert 'name="order"' in body
    assert "valid integer" in body.lower()


@pytest.mark.asyncio
async def test_ui_policy_preserves_404_for_missing_resources(client: AsyncClient, session_factory) -> None:
    field_id, _, _, _ = await _seed_policy_workspace(session_factory)

    missing_field = await client.post(
        "/ui/partials/fields/9999/policy/content-filters",
        content="name=loc_moi&severity=soft_warning&enabled=true&order=2&instruction=Can+xem+lai",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    missing_rule = await client.get(f"/ui/partials/fields/{field_id}/policy/editorial-rules/9999/edit")

    assert missing_field.status_code == 404
    assert missing_rule.status_code == 404
