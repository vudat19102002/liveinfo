# Field Source Management Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add manager-facing CRUD APIs for field-owned sources with validation feedback and readiness integration.

**Architecture:** Reuse the existing `FieldSource` model and `validate_source()` service. Add thin schemas, service functions, and field routes for list/create/update/delete. Keep `/setup` as the aggregate view and let readiness reflect source changes immediately.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Pydantic, pytest, ruff

---

## File Map

### Existing files expected to change

- `src/fields/router.py`
  - add source management endpoints under `/fields/{field_id}/sources`
- `src/fields/service.py`
  - add CRUD service functions for `FieldSource`
- `src/fields/schemas.py`
  - add request/response models for source management
- `src/fields/source_service.py`
  - reuse normalization/validation, extend only if tests prove needed
- `tests/test_field_setup_api.py`
  - keep existing setup/activate coverage intact
- `tests/test_field_readiness.py`
  - extend only if readiness behavior needs extra locking after source actions

### New files expected to be created

- `tests/test_field_sources_api.py`
  - API tests for source list/create/update/delete and validation feedback

---

### Task 1: Add source management API tests

**Files:**
- Create: `tests/test_field_sources_api.py`

- [ ] **Step 1: Write the failing list/create tests**

```python
@pytest.mark.asyncio
async def test_list_field_sources_returns_sources_for_field(client: AsyncClient, session_factory) -> None:
    ...
    response = await client.get(f"/fields/{field_id}/sources")
    assert response.status_code == 200
    assert len(response.json()["sources"]) == 1


@pytest.mark.asyncio
async def test_create_field_source_returns_source_and_validation_feedback(client: AsyncClient, session_factory) -> None:
    ...
    response = await client.post(
        f"/fields/{field_id}/sources",
        json={
            "source_name": "RSS A",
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
    assert response.status_code == 200
    payload = response.json()
    assert payload["source"]["source_name"] == "RSS A"
    assert payload["validation"]["ready_for_activation"] is True
```

- [ ] **Step 2: Write the failing invalid-create test**

```python
@pytest.mark.asyncio
async def test_create_field_source_rejects_missing_kind_and_collection_method(client: AsyncClient, session_factory) -> None:
    ...
    response = await client.post(
        f"/fields/{field_id}/sources",
        json={
            "source_name": "Nguon loi",
            "platform": "web",
            "source_kind": "",
            "collection_method": "",
            "entry_value": "https://example.com/feed.xml",
        },
    )
    assert response.status_code == 400
    assert response.json()["message"] == "Nguồn chưa hợp lệ"
    assert response.json()["blockers"]
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/test_field_sources_api.py -v`
Expected: FAIL with missing routes/schemas

- [ ] **Step 4: Commit test scaffold**

```bash
git add tests/test_field_sources_api.py
git commit -m "test: add field source api coverage"
```

---

### Task 2: Add source management schemas and list/create endpoints

**Files:**
- Modify: `src/fields/schemas.py`
- Modify: `src/fields/service.py`
- Modify: `src/fields/router.py`
- Test: `tests/test_field_sources_api.py`

- [ ] **Step 1: Add source request/response schemas**

```python
class FieldSourceCreate(BaseModel):
    source_name: str
    platform: str
    source_kind: str
    collection_method: str
    entry_value: str
    priority: int = 100
    enabled: bool = True
    trust_tier: str = "B"
    is_experimental: bool = False
    notes: str | None = None


class FieldSourceUpdate(BaseModel):
    source_name: str | None = None
    platform: str | None = None
    source_kind: str | None = None
    collection_method: str | None = None
    entry_value: str | None = None
    priority: int | None = None
    enabled: bool | None = None
    trust_tier: str | None = None
    is_experimental: bool | None = None
    notes: str | None = None
```

- [ ] **Step 2: Add minimal list/create service functions**

```python
async def list_field_sources(session: AsyncSession, field_id: int) -> list[FieldSource]:
    ...


async def create_field_source(session: AsyncSession, field_id: int, payload: schemas.FieldSourceCreate) -> schemas.FieldSourceMutationResponse:
    ...
```

- [ ] **Step 3: Add routes**

```python
@router.get("/{field_id}/sources", response_model=schemas.FieldSourceListResponse)
async def list_field_sources(...):
    ...


@router.post("/{field_id}/sources", response_model=schemas.FieldSourceMutationResponse)
async def create_field_source(...):
    ...
```

- [ ] **Step 4: Run tests to verify list/create pass**

Run: `pytest tests/test_field_sources_api.py -k "list_field_sources or create_field_source" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fields/schemas.py src/fields/service.py src/fields/router.py tests/test_field_sources_api.py
git commit -m "feat: add field source list and create apis"
```

---

### Task 3: Add update and delete endpoints for field sources

**Files:**
- Modify: `src/fields/service.py`
- Modify: `src/fields/router.py`
- Test: `tests/test_field_sources_api.py`

- [ ] **Step 1: Write the failing update/delete tests**

```python
@pytest.mark.asyncio
async def test_update_field_source_persists_enabled_and_priority(client: AsyncClient, session_factory) -> None:
    ...
    response = await client.patch(
        f"/fields/{field_id}/sources/{source_id}",
        json={"enabled": False, "priority": 5},
    )
    assert response.status_code == 200
    assert response.json()["source"]["enabled"] is False
    assert response.json()["source"]["priority"] == 5


@pytest.mark.asyncio
async def test_delete_field_source_removes_source(client: AsyncClient, session_factory) -> None:
    ...
    response = await client.delete(f"/fields/{field_id}/sources/{source_id}")
    assert response.status_code == 200
    assert response.json()["message"] == "Đã xóa nguồn"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_field_sources_api.py -k "update_field_source or delete_field_source" -v`
Expected: FAIL with missing endpoints/service

- [ ] **Step 3: Implement minimal update/delete logic**

```python
async def update_field_source(...):
    ...


async def delete_field_source(...):
    ...
```

- [ ] **Step 4: Run tests to verify update/delete pass**

Run: `pytest tests/test_field_sources_api.py -k "update_field_source or delete_field_source" -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fields/service.py src/fields/router.py tests/test_field_sources_api.py
git commit -m "feat: add field source update and delete apis"
```

---

### Task 4: Lock validation feedback and readiness integration

**Files:**
- Modify: `src/fields/service.py`
- Modify: `tests/test_field_sources_api.py`
- Test: `tests/test_field_readiness.py`

- [ ] **Step 1: Add failing tests for validation feedback and readiness impact**

```python
@pytest.mark.asyncio
async def test_create_experimental_field_source_returns_warning_feedback(client: AsyncClient, session_factory) -> None:
    ...
    assert response.status_code == 200
    assert response.json()["validation"]["warnings"]


@pytest.mark.asyncio
async def test_disabling_last_enabled_source_breaks_field_readiness(client: AsyncClient, session_factory) -> None:
    ...
    disable_response = await client.patch(..., json={"enabled": False})
    assert disable_response.status_code == 200

    setup_response = await client.get(f"/fields/{field_id}/setup")
    assert setup_response.json()["readiness"]["ready_for_activation"] is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_field_sources_api.py -k "experimental or readiness" -v`
Expected: FAIL until mutation responses include validation and readiness reflects changes

- [ ] **Step 3: Implement validation-rich mutation responses**

```python
class FieldSourceMutationResponse(BaseModel):
    message: str
    source: FieldSourceOut
    validation: SourceValidationOut
```

- [ ] **Step 4: Run tests to verify feedback and readiness pass**

Run: `pytest tests/test_field_sources_api.py tests/test_field_readiness.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fields/service.py src/fields/schemas.py tests/test_field_sources_api.py tests/test_field_readiness.py
git commit -m "feat: add source validation feedback to field setup"
```

---

## Spec Coverage Check

- Manager can list field sources: covered by Task 2
- Manager can create field source: covered by Tasks 1 and 2
- Manager can update field source: covered by Task 3
- Manager can delete field source: covered by Task 3
- Validation uses existing source validator: covered by Tasks 2 and 4
- Warnings for experimental sources: covered by Task 4
- Readiness reflects source changes: covered by Task 4
- Keep scope thin and manager-facing: covered by all tasks

## Placeholder Scan

- No TBD/TODO placeholders remain
- Each task includes concrete files, test targets, commands, and implementation direction

## Type Consistency Check

- Use `FieldSource` as the persistence model
- Use `FieldSourceCreate`, `FieldSourceUpdate`, `FieldSourceOut` for API schemas
- Use `FieldSourceMutationResponse` for create/update responses
- Reuse `FieldReadinessOut` via `/setup`; do not invent a second readiness type

## Notes for Execution

- Follow TDD strictly
- Keep create/update validation behavior consistent with `validate_source()`
- Prefer using `PATCH` for enable/disable instead of adding extra toggle routes
- Preserve existing `/fields/{id}/setup` contract while extending source operations
