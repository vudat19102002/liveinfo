# Field Setup Source Policy Schedule Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a simple field setup workspace that lets managers configure field info, field-owned sources, policies, and schedule slots with clear readiness feedback before activation.

**Architecture:** Extend the current control-plane backend instead of replacing it. Keep `field`/`package` compatibility, add schedule-slot and readiness logic as focused backend units, then expose them through field APIs so the UI can stay simple and non-wizard-based.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Alembic, Pydantic, pytest, ruff

---

## File Map

### Existing files expected to change

- `src/core/models/package.py`
  - add field-level setup/status properties if needed for readiness and ownership
- `src/fields/router.py`
  - expose new setup/readiness/schedule APIs
- `src/fields/service.py`
  - coordinate field setup save, validation, and activation checks
- `src/policies/service.py`
  - reuse structural validation for activation readiness
- `src/core/config.py`
  - only if new defaults are required for slot validation
- `src/ops/schemas.py`
  - only if readiness summaries are surfaced through ops views
- `tests/test_policy_api.py`
  - extend policy-related behavior where field activation depends on policy validation

### New files expected to be created

- `src/core/models/field_source.py`
  - field-owned source records
- `src/core/models/schedule_slot.py`
  - simple slot model
- `src/fields/schemas.py`
  - request/response models for setup workspace
- `src/fields/readiness.py`
  - readiness evaluation, blockers, warnings, suggestions
- `src/fields/source_service.py`
  - source validation and normalization
- `src/fields/schedule_service.py`
  - slot validation and collection-window calculations
- `tests/test_field_setup_api.py`
  - API tests for field setup workspace
- `tests/test_field_readiness.py`
  - readiness tests
- `tests/test_schedule_slots.py`
  - slot validation tests
- `alembic/versions/20260407_0005_field_sources_and_schedule_slots.py`
  - schema migration
- `docs/field-setup-guide.md`
  - concise end-user/operator guide based on the approved brainstorm

---

### Task 1: Add persistence for field-owned sources and schedule slots

**Files:**
- Create: `src/core/models/field_source.py`
- Create: `src/core/models/schedule_slot.py`
- Modify: `src/core/models/__init__.py`
- Modify: `src/core/models/package.py`
- Create: `alembic/versions/20260407_0005_field_sources_and_schedule_slots.py`
- Test: `tests/test_schedule_slots.py`

- [ ] **Step 1: Write the failing persistence test**

```python
@pytest.mark.asyncio
async def test_package_can_store_field_sources_and_schedule_slots(session: AsyncSession) -> None:
    package = Package(name="Field A", description="Demo field")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    source = FieldSource(
        package_id=package.id,
        source_name="RSS A",
        platform="web",
        source_kind="rss",
        collection_method="rss_then_crawl",
        entry_value="https://example.com/feed.xml",
        priority=10,
        enabled=True,
        trust_tier="A",
        is_experimental=False,
    )
    slot = ScheduleSlot(
        package_id=package.id,
        slot_name="ban_tin_sang",
        is_active=True,
        deadline_time=time(8, 0),
        timezone="Asia/Ho_Chi_Minh",
        delivery_target="sms_xml_feed",
        requires_manual_review=True,
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
        dedup_lookback_hours=24,
    )

    session.add_all([source, slot])
    await session.commit()

    saved_package = await session.get(Package, package.id)
    assert saved_package is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_schedule_slots.py::test_package_can_store_field_sources_and_schedule_slots -v`
Expected: FAIL with missing models/tables

- [ ] **Step 3: Write minimal models and migration**

```python
class FieldSource(Base):
    __tablename__ = "field_sources"
    id = mapped_column(Integer, primary_key=True)
    package_id = mapped_column(ForeignKey("packages.id", ondelete="CASCADE"), index=True)
    source_name = mapped_column(String(255), nullable=False)
    platform = mapped_column(String(50), nullable=False)
    source_kind = mapped_column(String(50), nullable=False)
    collection_method = mapped_column(String(50), nullable=False)
    entry_value = mapped_column(Text, nullable=False)
    priority = mapped_column(Integer, nullable=False, default=100)
    enabled = mapped_column(Boolean, nullable=False, default=True)
    trust_tier = mapped_column(String(10), nullable=False, default="B")
    is_experimental = mapped_column(Boolean, nullable=False, default=False)
    notes = mapped_column(Text, nullable=True)


class ScheduleSlot(Base):
    __tablename__ = "schedule_slots"
    id = mapped_column(Integer, primary_key=True)
    package_id = mapped_column(ForeignKey("packages.id", ondelete="CASCADE"), index=True)
    slot_name = mapped_column(String(120), nullable=False)
    is_active = mapped_column(Boolean, nullable=False, default=True)
    deadline_time = mapped_column(Time(timezone=False), nullable=False)
    timezone = mapped_column(String(64), nullable=False)
    delivery_target = mapped_column(String(120), nullable=False)
    requires_manual_review = mapped_column(Boolean, nullable=False, default=True)
    collection_window_hours = mapped_column(Integer, nullable=False, default=24)
    collection_cutoff_minutes_before_deadline = mapped_column(Integer, nullable=False, default=60)
    dedup_lookback_hours = mapped_column(Integer, nullable=False, default=24)
```

- [ ] **Step 4: Run tests to verify persistence passes**

Run: `pytest tests/test_schedule_slots.py::test_package_can_store_field_sources_and_schedule_slots -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/core/models/field_source.py src/core/models/schedule_slot.py src/core/models/__init__.py src/core/models/package.py alembic/versions/20260407_0005_field_sources_and_schedule_slots.py tests/test_schedule_slots.py
git commit -m "feat: add field sources and schedule slots"
```

---

### Task 2: Implement schedule-slot validation and collection window logic

**Files:**
- Create: `src/fields/schedule_service.py`
- Test: `tests/test_schedule_slots.py`

- [ ] **Step 1: Write the failing validation tests**

```python
def test_calculate_collection_window_from_deadline() -> None:
    deadline_at = datetime(2026, 4, 7, 8, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    slot = SlotConfig(
        deadline_time=time(8, 0),
        timezone="Asia/Ho_Chi_Minh",
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
    )

    window = build_collection_window(deadline_at, slot)

    assert window.collection_end_at.hour == 7
    assert window.collection_start_at == deadline_at - timedelta(hours=25)


def test_validate_slot_returns_blocker_for_missing_target() -> None:
    result = validate_slot(
        slot_name="ban_tin_sang",
        deadline_time=time(8, 0),
        timezone="Asia/Ho_Chi_Minh",
        delivery_target="",
        collection_window_hours=24,
        collection_cutoff_minutes_before_deadline=60,
    )

    assert result.blockers == [
        {
            "scope": "slot",
            "target": "ban_tin_sang",
            "message": 'Vấn đề: Slot "ban_tin_sang" chưa có target đầu ra',
            "action_hint": "Cần làm: Chọn target đầu ra cho slot này",
        }
    ]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_schedule_slots.py -k "collection_window or validate_slot" -v`
Expected: FAIL with missing functions/classes

- [ ] **Step 3: Write minimal schedule service**

```python
@dataclass(slots=True)
class CollectionWindow:
    collection_start_at: datetime
    collection_end_at: datetime


def build_collection_window(deadline_at: datetime, slot: SlotConfig) -> CollectionWindow:
    collection_end_at = deadline_at - timedelta(minutes=slot.collection_cutoff_minutes_before_deadline)
    collection_start_at = collection_end_at - timedelta(hours=slot.collection_window_hours)
    return CollectionWindow(collection_start_at=collection_start_at, collection_end_at=collection_end_at)


def validate_slot(...) -> ValidationSummary:
    ...
```

- [ ] **Step 4: Run tests to verify slot validation passes**

Run: `pytest tests/test_schedule_slots.py -k "collection_window or validate_slot" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fields/schedule_service.py tests/test_schedule_slots.py
git commit -m "feat: add schedule slot validation logic"
```

---

### Task 3: Implement source validation and supported-source checks

**Files:**
- Create: `src/fields/source_service.py`
- Test: `tests/test_field_readiness.py`

- [ ] **Step 1: Write the failing source validation tests**

```python
def test_validate_source_requires_kind_and_collection_method() -> None:
    result = validate_source(
        source_name="RSS A",
        platform="web",
        source_kind="",
        collection_method="",
        entry_value="https://example.com/feed.xml",
        enabled=True,
        trust_tier="A",
        is_experimental=False,
    )

    assert len(result.blockers) == 2


def test_validate_source_warns_for_experimental_source() -> None:
    result = validate_source(
        source_name="Twitter API bridge",
        platform="other_api",
        source_kind="api_provider",
        collection_method="third_party_api_poll",
        entry_value="https://third-party.example/api",
        enabled=True,
        trust_tier="C",
        is_experimental=True,
    )

    assert result.warnings[0]["message"].startswith("Lưu ý:")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_field_readiness.py -k "validate_source" -v`
Expected: FAIL with missing validation service

- [ ] **Step 3: Write minimal source validation**

```python
SUPPORTED_SOURCE_KINDS = {...}
SUPPORTED_COLLECTION_METHODS = {...}


def validate_source(...) -> ValidationSummary:
    ...
```

- [ ] **Step 4: Run tests to verify source validation passes**

Run: `pytest tests/test_field_readiness.py -k "validate_source" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fields/source_service.py tests/test_field_readiness.py
git commit -m "feat: add field source validation"
```

---

### Task 4: Implement readiness evaluation for field setup

**Files:**
- Create: `src/fields/readiness.py`
- Create: `src/fields/schemas.py`
- Modify: `src/fields/service.py`
- Test: `tests/test_field_readiness.py`

- [ ] **Step 1: Write the failing readiness tests**

```python
@pytest.mark.asyncio
async def test_readiness_returns_blocker_when_no_enabled_sources(session: AsyncSession) -> None:
    package = Package(name="Field A", description="Demo")
    session.add(package)
    await session.commit()
    await session.refresh(package)

    readiness = await evaluate_field_readiness(session, package.id)

    assert readiness.ready_for_activation is False
    assert readiness.blockers[0]["message"] == "Vấn đề: Chưa có nguồn nào đang bật"


@pytest.mark.asyncio
async def test_readiness_returns_warning_for_single_source(session: AsyncSession) -> None:
    ...
    assert readiness.warnings[0]["message"] == "Lưu ý: Field hiện chỉ có một nguồn dữ liệu"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_field_readiness.py -v`
Expected: FAIL with missing readiness evaluator

- [ ] **Step 3: Write readiness evaluator**

```python
async def evaluate_field_readiness(session: AsyncSession, package_id: int) -> FieldReadinessResult:
    package = await _load_package_with_setup(session, package_id)
    blockers = []
    warnings = []
    suggestions = []
    ...
    return FieldReadinessResult(
        overall_status="not_ready" if blockers else "ready",
        ready_for_activation=not blockers,
        blockers=blockers,
        warnings=warnings,
        suggestions=suggestions,
    )
```

- [ ] **Step 4: Run tests to verify readiness passes**

Run: `pytest tests/test_field_readiness.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fields/readiness.py src/fields/schemas.py src/fields/service.py tests/test_field_readiness.py
git commit -m "feat: add field readiness evaluation"
```

---

### Task 5: Add field setup APIs for sources, slots, readiness, and activation

**Files:**
- Modify: `src/fields/router.py`
- Modify: `src/fields/service.py`
- Modify: `src/fields/schemas.py`
- Test: `tests/test_field_setup_api.py`

- [ ] **Step 1: Write the failing API tests**

```python
@pytest.mark.asyncio
async def test_get_field_setup_returns_sources_policies_slots_and_readiness(client: AsyncClient) -> None:
    response = await client.get("/fields/1/setup")
    assert response.status_code == 200
    payload = response.json()
    assert "field" in payload
    assert "sources" in payload
    assert "schedule_slots" in payload
    assert "readiness" in payload


@pytest.mark.asyncio
async def test_activate_field_returns_blockers_when_not_ready(client: AsyncClient) -> None:
    response = await client.post("/fields/1/activate")
    assert response.status_code == 400
    assert response.json()["message"] == "Field chưa thể kích hoạt"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_field_setup_api.py -v`
Expected: FAIL with missing endpoints

- [ ] **Step 3: Add minimal APIs**

```python
@router.get("/{field_id}/setup", response_model=FieldSetupWorkspace)
async def get_field_setup(...):
    ...


@router.post("/{field_id}/activate")
async def activate_field(...):
    ...


@router.post("/{field_id}/pause")
async def pause_field(...):
    ...
```

- [ ] **Step 4: Run tests to verify APIs pass**

Run: `pytest tests/test_field_setup_api.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fields/router.py src/fields/service.py src/fields/schemas.py tests/test_field_setup_api.py
git commit -m "feat: add field setup and activation APIs"
```

---

### Task 6: Integrate activation rules with field status transitions

**Files:**
- Modify: `src/fields/service.py`
- Modify: `src/core/models/package.py`
- Test: `tests/test_field_setup_api.py`

- [ ] **Step 1: Write the failing activation transition tests**

```python
@pytest.mark.asyncio
async def test_activate_field_sets_status_to_active_when_ready(client: AsyncClient) -> None:
    ...
    response = await client.post(f"/fields/{field_id}/activate")
    assert response.status_code == 200
    assert response.json()["status"] == "active"


@pytest.mark.asyncio
async def test_pause_field_sets_status_to_paused(client: AsyncClient) -> None:
    ...
    response = await client.post(f"/fields/{field_id}/pause")
    assert response.status_code == 200
    assert response.json()["status"] == "paused"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_field_setup_api.py -k "activate_field or pause_field" -v`
Expected: FAIL with incorrect transitions

- [ ] **Step 3: Implement minimal status transition logic**

```python
async def activate_field(...):
    readiness = await evaluate_field_readiness(...)
    if not readiness.ready_for_activation:
        raise HTTPException(status_code=400, detail=...)
    package.status = "active"
```

- [ ] **Step 4: Run tests to verify transitions pass**

Run: `pytest tests/test_field_setup_api.py -k "activate_field or pause_field" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fields/service.py src/core/models/package.py tests/test_field_setup_api.py
git commit -m "feat: enforce field activation rules"
```

---

### Task 7: Add concise operator-facing guide

**Files:**
- Create: `docs/field-setup-guide.md`

- [ ] **Step 1: Write the guide draft**

```markdown
# Field Setup Guide

## Một field cần những gì
- Thông tin field
- Nguồn dữ liệu
- Policy
- Schedule slots

## Khi nào field được kích hoạt
- Có ít nhất một nguồn đang bật
- Policy hợp lệ
- Có ít nhất một slot đang bật
- Cấu hình lịch hợp lệ
```

- [ ] **Step 2: Review the guide for clarity**

Run: `sed -n '1,220p' docs/field-setup-guide.md`
Expected: short, user-friendly Vietnamese guidance with no internal jargon

- [ ] **Step 3: Commit**

```bash
git add docs/field-setup-guide.md
git commit -m "docs: add field setup guide"
```

---

## Spec Coverage Check

- Field setup as a single workspace: covered by Task 5
- Field-owned sources: covered by Tasks 1 and 3
- Policy-required activation: covered by Tasks 4, 5, and 6
- Schedule slot simple model: covered by Tasks 1 and 2
- Readiness panel with blockers/warnings/suggestions: covered by Task 4
- Field statuses (`draft`, `active`, `paused`, `inactive`): covered by Task 6
- User-facing guidance and simple feedback language: covered by Tasks 4, 5, and 7

## Placeholder Scan

- No TBD/TODO placeholders remain
- Each task contains concrete file paths, tests, commands, and implementation direction

## Type Consistency Check

- Use `package` as the technical model backing `field`
- Use `FieldSource` for source records
- Use `ScheduleSlot` for delivery slots
- Use `FieldReadinessResult` / `ValidationSummary` naming consistently across readiness and validation tasks

## Notes for Execution

- Follow TDD strictly for each task
- Keep commits small and task-scoped
- Preserve existing `/packages` compatibility while expanding `/fields`
- Prefer warnings/manual review over new hard blockers unless the spec explicitly requires blocking activation

