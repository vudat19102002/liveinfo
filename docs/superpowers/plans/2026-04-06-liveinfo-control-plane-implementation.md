# LiveInfo Control Plane Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade LiveInfo into a field-oriented content operations platform with a web control plane, Telegram operations plane, full-content acquisition, policy-driven filtering, and field-specific publishing.

**Architecture:** Keep the current FastAPI + Celery + Redis + PostgreSQL monolith, but expand it with clean module boundaries for field setup, acquisition, policy execution, control-plane APIs, and Telegram operations. Preserve the existing `package` table as the technical core while exposing it as `Linh vuc` in operator-facing surfaces.

**Tech Stack:** Python 3.11+, FastAPI async, SQLAlchemy 2.0, Alembic, Celery + Redis, PostgreSQL, structlog, aiogram 3.x, Jinja2 XML publishing, Anthropic Claude, LangGraph, pytest

---

## File Structure

### Existing files to extend

- `src/core/config.py` — add field-oriented config, acquisition limits, output routing settings
- `src/core/models/package.py` — extend field configuration columns
- `src/core/models/package_source.py` — add source entrypoint/acquisition metadata
- `src/core/models/raw_article.py` — add acquisition lifecycle and normalized content fields
- `src/packages/schemas.py` — rename operator-facing vocabulary to field semantics and expand API contracts
- `src/packages/service.py` — support new Excel schema and field setup metadata
- `src/packages/router.py` — add richer field setup endpoints
- `src/collectors/orchestrator.py` — split discovery from full-content fetch
- `src/collectors/tasks.py` — add acquisition tasks and rerun boundaries
- `src/processors/pipeline.py` — insert filter stage 1, threshold gate, top-N gate, compliance pass 2
- `src/processors/tasks.py` — pass new runtime config into processing pipeline
- `src/publishers/service.py` — route output into per-field folders and expose publish history data
- `src/bots/handlers/commands.py` — expand ops commands and field-specific test push support
- `src/main.py` — register new routers
- `alembic/versions/20260405_0001_initial_schema.py` or new migration files — evolve schema safely
- `docker-compose.yml` — add any needed env/config mounts for control-plane additions
- `README.md` — update setup and operator workflow

### New files to create

- `src/core/models/content_filter.py`
- `src/core/models/priority_rule.py`
- `src/core/models/editorial_rule.py`
- `src/core/models/filter_template.py`
- `src/core/models/filter_template_rule.py`
- `src/core/models/package_setup_review.py`
- `src/core/models/job_run.py`
- `src/core/models/publish_output.py`
- `src/fields/__init__.py`
- `src/fields/router.py`
- `src/fields/schemas.py`
- `src/fields/service.py`
- `src/setup_assistant/__init__.py`
- `src/setup_assistant/service.py`
- `src/setup_assistant/schemas.py`
- `src/acquisition/__init__.py`
- `src/acquisition/service.py`
- `src/acquisition/fetchers/__init__.py`
- `src/acquisition/fetchers/article_fetcher.py`
- `src/acquisition/fetchers/social_fetcher.py`
- `src/acquisition/normalizer.py`
- `src/policies/__init__.py`
- `src/policies/content_filters/service.py`
- `src/policies/priority/service.py`
- `src/policies/editorial/service.py`
- `src/policies/compiler.py`
- `src/ops/__init__.py`
- `src/ops/router.py`
- `src/ops/schemas.py`
- `src/ops/service.py`
- `tests/test_fields.py`
- `tests/test_setup_assistant.py`
- `tests/test_acquisition.py`
- `tests/test_policies.py`
- `tests/test_ops_api.py`

### Responsibility boundaries

- `fields/` owns field lifecycle and operator-facing CRUD.
- `setup_assistant/` owns AI guidance and setup scoring only.
- `acquisition/` owns full-content fetch and normalization only.
- `policies/` owns filter/priority/editorial execution only.
- `ops/` owns dashboards, status summaries, and quick-control APIs only.

---

### Task 1: Evolve Core Schema for Field-Oriented Operation

**Files:**
- Create: `src/core/models/content_filter.py`
- Create: `src/core/models/priority_rule.py`
- Create: `src/core/models/editorial_rule.py`
- Create: `src/core/models/filter_template.py`
- Create: `src/core/models/filter_template_rule.py`
- Create: `src/core/models/package_setup_review.py`
- Create: `src/core/models/job_run.py`
- Create: `src/core/models/publish_output.py`
- Modify: `src/core/models/package.py`
- Modify: `src/core/models/package_source.py`
- Modify: `src/core/models/raw_article.py`
- Modify: `src/core/models/__init__.py`
- Modify: `alembic/env.py`
- Create: `alembic/versions/20260406_0002_control_plane_schema.py`
- Test: `tests/test_fields.py`

- [ ] **Step 1: Write the failing schema test**

```python
async def test_field_schema_supports_filters_and_output_config(session):
    field = Package(
        name="Thoi su nong",
        description="Tin thoi su trong 24h",
        collect_schedule="*/15 * * * *",
        output_folder="thoi-su",
        test_group_chat_id="-100123",
        top_n_per_cycle=5,
        minimum_priority_score=70,
        collection_window_hours=24,
    )
    session.add(field)
    await session.flush()

    rule = ContentFilter(
        package_id=field.id,
        rule_name="Khong chong pha nha nuoc",
        severity="hard_block",
        instruction_text="Loai bo noi dung xuyen tac, da kich",
        is_active=True,
        sort_order=1,
    )
    session.add(rule)
    await session.commit()

    stored = await session.get(Package, field.id)
    assert stored.output_folder == "thoi-su"
    assert stored.collection_window_hours == 24
    assert stored.top_n_per_cycle == 5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_fields.py::test_field_schema_supports_filters_and_output_config -q`
Expected: FAIL with missing models and/or missing columns.

- [ ] **Step 3: Write minimal model and migration changes**

```python
class ContentFilter(Base):
    __tablename__ = "content_filters"

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("packages.id"), index=True)
    rule_name: Mapped[str] = mapped_column(String(255), nullable=False)
    severity: Mapped[str] = mapped_column(String(30), nullable=False)
    instruction_text: Mapped[str] = mapped_column(Text, nullable=False)
    examples_positive: Mapped[str | None] = mapped_column(Text)
    examples_negative: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
```

```python
class Package(Base):
    output_folder: Mapped[str | None] = mapped_column(String(255))
    test_group_chat_id: Mapped[str | None] = mapped_column(String(50))
    top_n_per_cycle: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    minimum_priority_score: Mapped[int] = mapped_column(Integer, default=70, nullable=False)
    collection_window_hours: Mapped[int] = mapped_column(Integer, default=24, nullable=False)
    process_schedule: Mapped[str | None] = mapped_column(String(120))
    publish_schedule: Mapped[str | None] = mapped_column(String(120))
    setup_score: Mapped[int | None] = mapped_column(Integer)
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_fields.py::test_field_schema_supports_filters_and_output_config -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/core/models src/core/config.py alembic tests/test_fields.py
git commit -m "feat: add control-plane schema primitives"
```

### Task 2: Upgrade Field Setup API and Excel Import

**Files:**
- Create: `src/fields/router.py`
- Create: `src/fields/schemas.py`
- Create: `src/fields/service.py`
- Modify: `src/packages/service.py`
- Modify: `src/packages/router.py`
- Modify: `src/main.py`
- Test: `tests/test_fields.py`

- [ ] **Step 1: Write the failing API tests**

```python
async def test_import_fields_excel_supports_new_columns(client, tmp_path):
    file_path = tmp_path / "fields.xlsx"
    build_workbook(
        file_path,
        headers=["STT", "Linh vuc", "Mo ta", "Nguon thong tin"],
        rows=[[1, "Thoi su", "Tin nong trong 24h", "https://vnexpress.net/rss/tin-moi-nhat.rss"]],
    )
    response = await client.post(f"/fields/import-excel?file_path={file_path}")
    assert response.status_code == 200
    payload = response.json()
    assert payload["imported"] == 1
    assert payload["sources_created"] == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_fields.py::test_import_fields_excel_supports_new_columns -q`
Expected: FAIL with missing route and/or unsupported schema.

- [ ] **Step 3: Implement field-facing schemas and service**

```python
class FieldCreate(BaseModel):
    name: str
    description: str
    keywords: str | None = None
    collect_schedule: str | None = None
    process_schedule: str | None = None
    publish_schedule: str | None = None
    output_folder: str | None = None
    test_group_chat_id: str | None = None
    top_n_per_cycle: int = 5
    minimum_priority_score: int = 70
    collection_window_hours: int = 24
```

```python
@router.post("/fields/import-excel")
async def import_fields_excel(file_path: str | None = None, session: AsyncSession = Depends(get_session)):
    return await field_service.import_fields_excel(session, file_path=file_path)
```

- [ ] **Step 4: Run targeted tests**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_fields.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/fields src/packages src/main.py tests/test_fields.py
git commit -m "feat: add field setup APIs and excel import"
```

### Task 3: Build the Setup Assistant

**Files:**
- Create: `src/setup_assistant/schemas.py`
- Create: `src/setup_assistant/service.py`
- Modify: `src/fields/service.py`
- Test: `tests/test_setup_assistant.py`

- [ ] **Step 1: Write the failing assistant test**

```python
async def test_setup_assistant_scores_vague_configuration():
    result = await review_field_setup(
        name="Tin",
        description="Lay tin moi",
        sources=["https://vnexpress.net"],
    )
    assert result.score < 70
    assert any("qua rong" in issue.lower() for issue in result.issues)
    assert any("entrypoint" in suggestion.lower() for suggestion in result.suggestions)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_setup_assistant.py::test_setup_assistant_scores_vague_configuration -q`
Expected: FAIL with missing service.

- [ ] **Step 3: Implement minimal assistant service**

```python
async def review_field_setup(name: str, description: str, sources: list[str]) -> SetupReviewResult:
    issues: list[str] = []
    suggestions: list[str] = []
    score = 100

    if len(name.strip()) < 5:
        issues.append("Ten linh vuc qua ngan")
        score -= 15
    if len(description.strip()) < 40:
        issues.append("Mo ta chua du chi tiet")
        score -= 25
    if any(source.rstrip("/") in {"https://vnexpress.net", "https://dantri.com.vn"} for source in sources):
        issues.append("Nguon website qua rong, nen dung entrypoint cu the")
        suggestions.append("Them RSS, category page, hoac tag page phu hop linh vuc")
        score -= 20

    return SetupReviewResult(score=max(score, 0), issues=issues, suggestions=suggestions)
```

- [ ] **Step 4: Run targeted tests**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_setup_assistant.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/setup_assistant src/fields tests/test_setup_assistant.py
git commit -m "feat: add field setup assistant"
```

### Task 4: Introduce Full-Content Acquisition and Normalization

**Files:**
- Create: `src/acquisition/service.py`
- Create: `src/acquisition/normalizer.py`
- Create: `src/acquisition/fetchers/article_fetcher.py`
- Modify: `src/collectors/orchestrator.py`
- Modify: `src/collectors/adapters/rss.py`
- Test: `tests/test_acquisition.py`

- [ ] **Step 1: Write the failing acquisition test**

```python
async def test_rss_item_fetches_full_article_before_persisting_raw(httpx_mock):
    httpx_mock.add_response(
        url="https://example.com/post-1",
        text="<html><body><article><h1>Tieu de</h1><p>Noi dung day du</p></article></body></html>",
    )
    item = await fetch_full_article(
        title="Tom tat ngan",
        url="https://example.com/post-1",
        source_type="rss",
    )
    assert item.raw_html is not None
    assert "Noi dung day du" in item.normalized_text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_acquisition.py::test_rss_item_fetches_full_article_before_persisting_raw -q`
Expected: FAIL with missing fetcher.

- [ ] **Step 3: Implement full-content fetch and normalize**

```python
async def fetch_full_article(*, title: str, url: str, source_type: str) -> AcquisitionResult:
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
    raw_html = response.text
    normalized_text = normalize_html_to_text(raw_html)
    return AcquisitionResult(
        title=title,
        canonical_url=str(response.url),
        raw_html=raw_html,
        normalized_text=normalized_text,
        fetch_status="fetched",
        acquisition_method="article_fetch",
    )
```

- [ ] **Step 4: Run acquisition tests**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_acquisition.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/acquisition src/collectors tests/test_acquisition.py
git commit -m "feat: add full-content acquisition pipeline"
```

### Task 5: Add Policy Engine for Filters, Priority, and Editorial

**Files:**
- Create: `src/policies/compiler.py`
- Create: `src/policies/content_filters/service.py`
- Create: `src/policies/priority/service.py`
- Create: `src/policies/editorial/service.py`
- Modify: `src/processors/pipeline.py`
- Modify: `src/processors/clients/claude.py`
- Test: `tests/test_policies.py`

- [ ] **Step 1: Write the failing policy test**

```python
async def test_content_filters_block_or_warn_by_compiled_rules():
    rules = [
        ContentFilter(rule_name="Khong chong pha", severity="hard_block", instruction_text="Loai bo noi dung chong pha", is_active=True, sort_order=1),
        ContentFilter(rule_name="Noi dung nhay cam", severity="soft_warning", instruction_text="Gan co voi noi dung nhay cam", is_active=True, sort_order=2),
    ]
    prompt = compile_content_filter_prompt("Thoi su", "Tin 24h", rules)
    assert "Khong chong pha" in prompt
    assert "Noi dung nhay cam" in prompt
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_policies.py::test_content_filters_block_or_warn_by_compiled_rules -q`
Expected: FAIL with missing compiler.

- [ ] **Step 3: Implement prompt compiler and pipeline hooks**

```python
def compile_content_filter_prompt(field_name: str, field_description: str, rules: list[ContentFilter]) -> str:
    ordered = sorted([rule for rule in rules if rule.is_active], key=lambda rule: rule.sort_order)
    lines = [f"Linh vuc: {field_name}", f"Mo ta: {field_description}", "Ap dung cac rule sau:"]
    for rule in ordered:
        lines.append(f"- [{rule.severity}] {rule.rule_name}: {rule.instruction_text}")
    lines.append('Tra ve JSON voi status = "pass" | "hard_block" | "soft_warning" va reason.')
    return "\n".join(lines)
```

```python
if filter_result.status == "hard_block":
    create_rejected_processed_article(...)
elif filter_result.status == "soft_warning":
    candidate.warning_flags = filter_result.matched_rules
```

- [ ] **Step 4: Run policy and processor tests**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_policies.py tests/test_processors.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/policies src/processors tests/test_policies.py tests/test_processors.py
git commit -m "feat: add policy engine and compiled runtime prompts"
```

### Task 6: Extend Processing Pipeline with 24h, Minimum Score, and Top N

**Files:**
- Modify: `src/processors/pipeline.py`
- Modify: `src/core/config.py`
- Test: `tests/test_processors.py`

- [ ] **Step 1: Write the failing pipeline selection test**

```python
async def test_process_package_applies_24h_window_min_score_and_top_n(session):
    package = await create_package(
        session,
        collection_window_hours=24,
        minimum_priority_score=80,
        top_n_per_cycle=2,
    )
    await create_raw_article(session, package.id, title="Fresh high", published_at=utc_now() - timedelta(hours=1))
    await create_raw_article(session, package.id, title="Fresh low", published_at=utc_now() - timedelta(hours=2))
    await create_raw_article(session, package.id, title="Old high", published_at=utc_now() - timedelta(hours=30))
    result = await process_package(session, package.id, claude_client=StubClaudeClient(), raw_limit=10)
    assert result["saved"] == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_processors.py::test_process_package_applies_24h_window_min_score_and_top_n -q`
Expected: FAIL because current pipeline does not enforce all gates together.

- [ ] **Step 3: Implement gating logic**

```python
eligible_articles = [
    article for article in raw_articles
    if article.published_at and article.published_at >= now_utc - timedelta(hours=package.collection_window_hours)
]

ranked_candidates = [candidate for candidate in candidates if candidate.relevance_score >= package.minimum_priority_score]
selected_candidates = select_top_candidates(ranked_candidates, limit=package.top_n_per_cycle)
```

- [ ] **Step 4: Run processor tests**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_processors.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/processors src/core/config.py tests/test_processors.py
git commit -m "feat: enforce field time window threshold and top-n selection"
```

### Task 7: Build Web Ops and Dashboard APIs

**Files:**
- Create: `src/ops/router.py`
- Create: `src/ops/schemas.py`
- Create: `src/ops/service.py`
- Modify: `src/main.py`
- Test: `tests/test_ops_api.py`

- [ ] **Step 1: Write the failing dashboard test**

```python
async def test_dashboard_returns_field_and_pipeline_kpis(client, seeded_db):
    response = await client.get("/ops/dashboard")
    assert response.status_code == 200
    payload = response.json()
    assert "field_counts" in payload
    assert "pipeline_counts" in payload
    assert "service_health" in payload
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_ops_api.py::test_dashboard_returns_field_and_pipeline_kpis -q`
Expected: FAIL with missing route.

- [ ] **Step 3: Implement ops service and router**

```python
@router.get("/ops/dashboard", response_model=DashboardResponse)
async def get_dashboard(session: AsyncSession = Depends(get_session)):
    return await ops_service.build_dashboard(session)
```

```python
async def build_dashboard(session: AsyncSession) -> DashboardResponse:
    return DashboardResponse(
        field_counts={"active": active_count, "paused": paused_count, "inactive": inactive_count},
        pipeline_counts={"pending_review": pending_count, "approved": approved_count, "published": published_count},
        service_health={"database": "ok", "redis": "ok", "celery_worker": "ok"},
    )
```

- [ ] **Step 4: Run ops tests**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_ops_api.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/ops src/main.py tests/test_ops_api.py
git commit -m "feat: add web control-plane ops APIs"
```

### Task 8: Expand Telegram Operations Plane

**Files:**
- Modify: `src/bots/handlers/commands.py`
- Modify: `src/bots/bot.py`
- Test: `tests/test_bot.py`

- [ ] **Step 1: Write the failing bot command test**

```python
async def test_collect_command_triggers_field_collection(bot_session, message_factory):
    message = message_factory("/collect 1")
    response = await handle_collect_command(message, bot_session)
    assert "Da dua vao hang doi collect" in response
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_bot.py::test_collect_command_triggers_field_collection -q`
Expected: FAIL with missing command.

- [ ] **Step 3: Implement new ops commands and inline flow**

```python
@router.message(Command("collect"))
async def collect_command(message: Message, session: AsyncSession) -> None:
    if await _deny_if_unauthorized(message):
        return
    field_id = _parse_single_int_arg(message.text)
    task = celery_app.send_task("collectors.collect_package", args=[field_id])
    await message.answer(f"Da dua vao hang doi collect cho linh vuc {field_id}. Task: {task.id}")
```

- [ ] **Step 4: Run bot tests**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_bot.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/bots tests/test_bot.py
git commit -m "feat: expand telegram ops commands"
```

### Task 9: Route Publishing by Field Output Folder and History

**Files:**
- Modify: `src/publishers/service.py`
- Modify: `src/publishers/tasks.py`
- Test: `tests/test_publisher.py`

- [ ] **Step 1: Write the failing publish routing test**

```python
async def test_publish_approved_writes_into_field_output_folder(session, tmp_path):
    package = await create_package(session, output_folder="thoi-su")
    article = await create_approved_processed_article(session, package.id)
    result = await publish_approved(session, base_output_dir=tmp_path)
    assert result["published"] == 1
    assert (tmp_path / "thoi-su").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_publisher.py::test_publish_approved_writes_into_field_output_folder -q`
Expected: FAIL with missing folder routing.

- [ ] **Step 3: Implement field-specific output routing**

```python
field_folder = package.output_folder or f"package-{package.id}"
output_dir = Path(base_output_dir) / field_folder
output_dir.mkdir(parents=True, exist_ok=True)
output_file = output_dir / f"package_{package.id}_{timestamp}.xml"
```

- [ ] **Step 4: Run publisher tests**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_publisher.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/publishers tests/test_publisher.py
git commit -m "feat: route xml output by field"
```

### Task 10: Final Wiring, Docs, and Full Verification

**Files:**
- Modify: `README.md`
- Modify: `docker-compose.yml`
- Modify: `src/main.py`
- Test: `tests/test_fields.py`
- Test: `tests/test_setup_assistant.py`
- Test: `tests/test_acquisition.py`
- Test: `tests/test_policies.py`
- Test: `tests/test_ops_api.py`
- Test: `tests/test_collectors.py`
- Test: `tests/test_processors.py`
- Test: `tests/test_bot.py`
- Test: `tests/test_publisher.py`
- Test: `tests/test_utils.py`

- [ ] **Step 1: Write the failing integration expectation list**

```text
Expected operator flow:
1. Create field via web
2. Review setup score
3. Add sources and templates
4. Collect raw
5. Fetch full content
6. Filter/rank/edit
7. Review in Telegram
8. Publish XML into field folder
```

- [ ] **Step 2: Run the full test suite before final wiring**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest -q`
Expected: either failures from missing wiring or green after prior tasks.

- [ ] **Step 3: Finish wiring and docs**

```yaml
# docker-compose.yml
services:
  app:
    environment:
      PROCESSOR_RAW_LIMIT: ${PROCESSOR_RAW_LIMIT:-10}
```

```markdown
# README excerpt
## Field-first operator flow
1. Create a field on the web UI
2. Let setup assistant review the configuration
3. Add source entrypoints
4. Choose filter, priority, and editorial templates
5. Trigger collect/process/publish or wait for schedules
6. Review pending items in Telegram
```

- [ ] **Step 4: Run full verification**

Run: `.worktrees/feature/liveinfo-phase2-5/.venv/bin/python -m pytest tests/test_fields.py tests/test_setup_assistant.py tests/test_acquisition.py tests/test_policies.py tests/test_ops_api.py tests/test_collectors.py tests/test_processors.py tests/test_bot.py tests/test_publisher.py tests/test_utils.py -q`
Expected: PASS

Run: `docker compose config`
Expected: valid compose output

- [ ] **Step 5: Commit**

```bash
git add README.md docker-compose.yml src/main.py tests
git commit -m "docs: finalize control-plane upgrade wiring"
```

---

## Self-Review

### Spec coverage

- Field-oriented control plane: covered by Tasks 1, 2, 7, 10
- AI setup assistant: covered by Task 3
- Full-content acquisition: covered by Task 4
- Policy split into filters, priority, editorial: covered by Tasks 1 and 5
- 24h + minimum score + top N: covered by Task 6
- Telegram ops expansion: covered by Task 8
- Field-specific output routing: covered by Task 9

### Placeholder scan

- No `TODO` or `TBD` placeholders remain in the task steps.
- Each task has specific files, tests, and concrete commands.

### Type consistency

- `collection_window_hours`, `minimum_priority_score`, and `top_n_per_cycle` are used consistently across schema, APIs, and pipeline tasks.
- Policy table names remain aligned with the approved spec:
  - `content_filters`
  - `priority_rules`
  - `editorial_rules`

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-04-06-liveinfo-control-plane-implementation.md`. Two execution options:

**1. Subagent-Driven (recommended)** - I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** - Execute tasks in this session using executing-plans, batch execution with checkpoints

Which approach?
