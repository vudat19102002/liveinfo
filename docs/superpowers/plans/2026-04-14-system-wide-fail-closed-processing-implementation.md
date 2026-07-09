# System-Wide Fail-Closed Processing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove silent fallback behavior across LiveInfo, stop processing at the failing stage, persist stage-aware failure metadata, and surface trustworthy failures in the manager-facing UI.

**Architecture:** Extend the existing pipeline instead of replacing it: keep current broad lifecycle statuses, add explicit failure metadata to `ProcessedArticle`, remove synthetic AI fallbacks in the Claude client + processor pipeline, gate review/publish on true completion, and expose errors in the current HTMX/Jinja control-plane workspaces.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Celery, Jinja2, HTMX, pytest, Ruff

---

## File Structure

**Modify:**
- `src/core/models/processed_article.py` - add stage-specific failure metadata to processed articles
- `src/processors/clients/claude.py` - remove silent fallback generation and normalize provider exceptions
- `src/processors/pipeline.py` - stop at failing stage, persist failure state, gate stage transitions
- `src/reviews/service.py` - exclude failed-processing items from pending review and review actions
- `src/reviews/router.py` - preserve response shape if failure-aware filtering changes counts
- `src/publishes/service.py` - enforce fail-closed publish behavior and explicit validation/channel failures
- `src/publishers/service.py` - ensure publish success only when channel execution truly succeeds
- `src/web/ui_router.py` - add failure summaries to field directory/setup/review/publish contexts
- `src/web/templates/fields/index.html` - expose failure counts/summaries per field
- `src/web/templates/fields/setup.html` - surface field processing/collection failure information
- `src/web/templates/partials/fields/readiness_panel.html` - include stage-specific failure items in readiness/checklist UI
- `src/web/templates/reviews/queue.html` - field-level warning blocks for processing failures
- `src/web/templates/partials/reviews/queue_region.html` - show blocked/failure notices separate from review-ready queue
- `src/web/templates/publishes/workspace.html` - ensure publish errors are explicit
- `src/web/templates/partials/publishes/field_group.html` - inline field-level publish failure details
- `src/web/templates/partials/publishes/feedback.html` - carry structured fail-closed publish messaging
- `src/core/config.py` - optionally introduce explicit config for full-input AI behavior / fallback disable flags if needed

**Create:**
- `alembic/versions/<timestamp>_add_processed_article_failure_metadata.py` - schema migration for failure fields

**Test:**
- `tests/test_claude_rate_limit_integration.py`
- `tests/test_policies.py`
- `tests/test_review_api.py`
- `tests/test_ui_reviews_queue.py`
- `tests/test_publish_api.py`
- `tests/test_publisher.py`
- `tests/test_ui_publishes_workspace.py`
- `tests/test_ui_field_directory.py`
- `tests/test_ui_field_setup_workspace.py`
- `tests/test_manager_flow_acceptance.py`

---

### Task 1: Add explicit failure metadata to processed articles

**Files:**
- Modify: `src/core/models/processed_article.py`
- Create: `alembic/versions/<timestamp>_add_processed_article_failure_metadata.py`
- Test: `tests/test_manager_flow_acceptance.py`

- [ ] **Step 1: Write the failing model/schema test**

Add assertions to an existing integration test or create a small new one that expects a processed article to persist:

```python
assert article.failure_stage is None
assert article.failure_code is None
assert article.failure_message is None
assert article.failed_at is None
assert article.retryable is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_manager_flow_acceptance.py -q`
Expected: FAIL because the new columns/attributes do not exist.

- [ ] **Step 3: Add the model fields**

Update `ProcessedArticle` with nullable failure metadata:

```python
failure_stage: Mapped[str | None] = mapped_column(String(40), nullable=True)
failure_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
failure_message: Mapped[str | None] = mapped_column(Text, nullable=True)
failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
retryable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
```

- [ ] **Step 4: Add the Alembic migration**

Create a migration that adds the five columns above with safe nullable defaults.

- [ ] **Step 5: Run tests and migration-targeted checks**

Run:
- `pytest tests/test_manager_flow_acceptance.py -q`
- `ruff check src/core/models/processed_article.py`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/core/models/processed_article.py alembic/versions tests/test_manager_flow_acceptance.py
git commit -m "feat: add processed article failure metadata"
```

### Task 2: Remove silent fallback text generation from Claude client

**Files:**
- Modify: `src/processors/clients/claude.py`
- Test: `tests/test_claude_rate_limit_integration.py`, `tests/test_policies.py`

- [ ] **Step 1: Write failing tests for no-fallback behavior**

Add tests asserting that provider failure in `summarize()` and `edit()` raises a structured exception or propagates a failure signal instead of returning snippet text.

```python
with pytest.raises(Exception):
    await client.summarize(...)

with pytest.raises(Exception):
    await client.edit(...)
```

And assert no return value contains `...` fallback snippet behavior.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_claude_rate_limit_integration.py tests/test_policies.py -q`
Expected: FAIL because current client falls back to `_fallback_summary()` / `_fallback_edit()`.

- [ ] **Step 3: Replace fallback returns with explicit failure propagation**

In `ClaudeClient`:

```python
except Exception as exc:
    logger.warning("claude.summarize_failed", error=str(exc), title=title)
    raise
```

and similarly for `edit()` and standards/content-filter paths where pass/fallback is currently fabricated.

- [ ] **Step 4: Add error normalization helpers**

Add a small helper that maps provider exceptions into normalized codes such as:

```python
def _classify_provider_error(exc: Exception) -> tuple[str, str, bool]:
    ...
```

Return `(failure_code, failure_message, retryable)`.

- [ ] **Step 5: Run focused tests**

Run: `pytest tests/test_claude_rate_limit_integration.py tests/test_policies.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/processors/clients/claude.py tests/test_claude_rate_limit_integration.py tests/test_policies.py
git commit -m "refactor: remove silent claude fallbacks"
```

### Task 3: Make processor pipeline fail-closed by stage

**Files:**
- Modify: `src/processors/pipeline.py`
- Test: `tests/test_policies.py`, `tests/test_manager_flow_acceptance.py`

- [ ] **Step 1: Write failing pipeline tests**

Add tests for each failure gate:

```python
assert processed.status == "processing"
assert processed.failure_stage == "summary"
assert processed.summary == ""
assert processed.edited_content == ""
```

and similarly for edit/content-filter failure.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_policies.py tests/test_manager_flow_acceptance.py -q`
Expected: FAIL because current pipeline writes synthetic outputs or continues to later stages.

- [ ] **Step 3: Add stage failure persistence helper**

In `src/processors/pipeline.py`, add a helper like:

```python
async def _mark_processing_failure(
    session: AsyncSession,
    processed_article: ProcessedArticle,
    *,
    stage: str,
    code: str,
    message: str,
    retryable: bool,
) -> None:
    processed_article.failure_stage = stage
    processed_article.failure_code = code
    processed_article.failure_message = message
    processed_article.failed_at = datetime.now(timezone.utc)
    processed_article.retryable = retryable
    processed_article.processing_updated_at = datetime.now(timezone.utc)
    await session.commit()
```

- [ ] **Step 4: Gate each stage**

Wrap content filter, summary, standards, and edit calls so that failures:
- mark failure metadata
- keep `status="processing"`
- stop processing immediately
- never synthesize `summary` or `edited_content`
- never finalize as `pending_review`

- [ ] **Step 5: Ensure successful finalize clears failure metadata**

When a later retry succeeds:

```python
processed_article.failure_stage = None
processed_article.failure_code = None
processed_article.failure_message = None
processed_article.failed_at = None
processed_article.retryable = False
```

- [ ] **Step 6: Run focused processor tests**

Run: `pytest tests/test_policies.py tests/test_manager_flow_acceptance.py -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/processors/pipeline.py tests/test_policies.py tests/test_manager_flow_acceptance.py
git commit -m "feat: make processor stages fail closed"
```

### Task 4: Gate review queue on real processing completion

**Files:**
- Modify: `src/reviews/service.py`, `src/web/ui_router.py`, `src/web/templates/reviews/queue.html`, `src/web/templates/partials/reviews/queue_region.html`
- Test: `tests/test_review_api.py`, `tests/test_ui_reviews_queue.py`

- [ ] **Step 1: Write failing tests**

Add tests asserting:
- failed-processing articles do not appear in `/reviews/pending`
- review UI shows field-level processing error notice when failures exist

```python
assert failed_article.id not in {item["id"] for item in payload["items"]}
assert "Tóm tắt AI thất bại" in body
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_review_api.py tests/test_ui_reviews_queue.py -q`
Expected: FAIL.

- [ ] **Step 3: Filter review-ready articles strictly**

In `reviews/service.py`, require:

```python
ProcessedArticle.status == "pending_review"
ProcessedArticle.failure_stage.is_(None)
ProcessedArticle.summary != ""
ProcessedArticle.edited_content != ""
```

- [ ] **Step 4: Add field-level blocked counts/context**

In `ui_router.py`, compute per-field blocked-processing summaries and pass them into queue templates.

- [ ] **Step 5: Render blocked-processing notices in UI**

Show a message above the queue region such as:

```html
<div>Field này có 3 bài đang lỗi ở bước Tóm tắt AI. Chúng chưa được đưa vào hàng đợi duyệt.</div>
```

- [ ] **Step 6: Run focused tests**

Run: `pytest tests/test_review_api.py tests/test_ui_reviews_queue.py -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/reviews/service.py src/web/ui_router.py src/web/templates/reviews/queue.html src/web/templates/partials/reviews/queue_region.html tests/test_review_api.py tests/test_ui_reviews_queue.py
git commit -m "feat: hide failed processing items from review queue"
```

### Task 5: Make publish execution fail-closed and channel-explicit

**Files:**
- Modify: `src/publishes/service.py`, `src/publishers/service.py`, `src/web/ui_router.py`, `src/web/templates/partials/publishes/field_group.html`, `src/web/templates/partials/publishes/feedback.html`
- Test: `tests/test_publish_api.py`, `tests/test_publisher.py`, `tests/test_ui_publishes_workspace.py`

- [ ] **Step 1: Write failing publish tests**

Add tests for:
- XML failure leaves article approved and not published
- Telegram failure leaves article approved and not published
- invalid config does not partially mark success

```python
assert refreshed.status == "approved"
assert refreshed.published_at is None
assert payload["result"]["failed"] == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_publish_api.py tests/test_publisher.py tests/test_ui_publishes_workspace.py -q`
Expected: FAIL.

- [ ] **Step 3: Enforce atomic article publish semantics**

In publish services, only transition an article to `published` after all selected channels for that article succeed according to the chosen publish atomicity rule.

- [ ] **Step 4: Return structured channel failures**

Make result payload include errors like:

```python
{"field_id": 55, "channel": "telegram", "failure_code": "publish_telegram_failed", "failure_message": "..."}
```

- [ ] **Step 5: Render inline publish errors in the field group**

Use the existing field-group error area to show channel/config-specific errors instead of vague failure text.

- [ ] **Step 6: Run focused publish tests**

Run: `pytest tests/test_publish_api.py tests/test_publisher.py tests/test_ui_publishes_workspace.py -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/publishes/service.py src/publishers/service.py src/web/ui_router.py src/web/templates/partials/publishes/field_group.html src/web/templates/partials/publishes/feedback.html tests/test_publish_api.py tests/test_publisher.py tests/test_ui_publishes_workspace.py
git commit -m "feat: make publish fail closed by channel"
```

### Task 6: Surface failures in Field Directory and Setup

**Files:**
- Modify: `src/web/ui_router.py`, `src/web/templates/fields/index.html`, `src/web/templates/partials/fields/table.html`, `src/web/templates/fields/setup.html`, `src/web/templates/partials/fields/readiness_panel.html`
- Test: `tests/test_ui_field_directory.py`, `tests/test_ui_field_setup_workspace.py`

- [ ] **Step 1: Write failing UI tests**

Add tests for field-level processing failures:

```python
assert "Lỗi xử lý AI" in body
assert "Tóm tắt AI thất bại" in body
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_ui_field_directory.py tests/test_ui_field_setup_workspace.py -q`
Expected: FAIL.

- [ ] **Step 3: Add failure aggregates to field contexts**

Extend `_field_directory_context(...)` and setup loaders with counts grouped by `failure_stage` and recent failure messages.

- [ ] **Step 4: Render fail-closed readiness items**

In readiness panel, add checklist/warning items for blocked stages such as:

```html
<li>Tóm tắt AI thất bại ở 2 bài gần đây</li>
```

- [ ] **Step 5: Render field-directory row hints**

Add compact operator hints like:

```html
<div>Lỗi xử lý AI: 2 · Tóm tắt: 1 · Biên tập: 1</div>
```

- [ ] **Step 6: Run focused tests**

Run: `pytest tests/test_ui_field_directory.py tests/test_ui_field_setup_workspace.py -q`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/web/ui_router.py src/web/templates/fields/index.html src/web/templates/partials/fields/table.html src/web/templates/fields/setup.html src/web/templates/partials/fields/readiness_panel.html tests/test_ui_field_directory.py tests/test_ui_field_setup_workspace.py
git commit -m "feat: surface fail-closed errors in field workspaces"
```

### Task 7: Tighten collector/source visibility without inventing downstream success

**Files:**
- Modify: `src/collectors/orchestrator.py`, `src/web/ui_router.py`, related source/setup templates as needed
- Test: `tests/test_acquisition.py`, `tests/test_ui_field_setup_workspace.py`

- [ ] **Step 1: Write failing tests**

Add tests asserting a fetch/normalization failure is surfaced as source health and does not create review-ready downstream content.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_acquisition.py tests/test_ui_field_setup_workspace.py -q`
Expected: FAIL if current UI or service ignores these states.

- [ ] **Step 3: Propagate source failure state into field setup context**

Add source failure summaries from `fetch_status` / `normalization_status` into the setup workspace.

- [ ] **Step 4: Render setup warnings**

Show source-level messages such as:

```html
<div>Nguồn RSS VnExpress gặp lỗi thu thập gần nhất và chưa tạo được nội dung đầy đủ.</div>
```

- [ ] **Step 5: Run focused tests**

Run: `pytest tests/test_acquisition.py tests/test_ui_field_setup_workspace.py -q`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/collectors/orchestrator.py src/web/ui_router.py tests/test_acquisition.py tests/test_ui_field_setup_workspace.py
git commit -m "feat: surface source failures in setup workspace"
```

### Task 8: Full verification and repo hygiene

**Files:**
- Verify all touched files

- [ ] **Step 1: Run focused regression slices**

Run:

```bash
pytest \
  tests/test_claude_rate_limit_integration.py \
  tests/test_policies.py \
  tests/test_review_api.py \
  tests/test_ui_reviews_queue.py \
  tests/test_publish_api.py \
  tests/test_publisher.py \
  tests/test_ui_publishes_workspace.py \
  tests/test_ui_field_directory.py \
  tests/test_ui_field_setup_workspace.py \
  tests/test_manager_flow_acceptance.py -q
```

Expected: PASS.

- [ ] **Step 2: Run Ruff**

Run:

```bash
ruff check src tests
```

Expected: `All checks passed!`

- [ ] **Step 3: Run full suite**

Run:

```bash
pytest -q
```

Expected: PASS with at most known non-blocking warnings.

- [ ] **Step 4: Repo hygiene cleanup**

Run:

```bash
find src tests -type d -name '__pycache__' -prune -exec rm -rf {} +
```

- [ ] **Step 5: Re-run a focused smoke slice after cleanup**

Run:

```bash
pytest tests/test_ui_reviews_queue.py tests/test_ui_publishes_workspace.py -q
```

Expected: PASS.

- [ ] **Step 6: Final commit**

```bash
git add src tests alembic docs
git commit -m "feat: enforce fail-closed processing across liveinfo"
```
