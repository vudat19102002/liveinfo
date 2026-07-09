# LiveInfo Fail-Closed Handoff

Date: 2026-04-14

## Project

- Repo: `dichvu_liveInfo`
- Stack: FastAPI, SQLAlchemy async, Celery, Jinja2, HTMX

## Current System Rule

This repo is being refactored to follow a strict fail-closed rule across the whole system:

- lỗi ở đâu dừng ở đó
- thông báo đúng ở đó
- không silent fallback
- không fabricated AI output
- `pending_review` chỉ chứa bài đã qua đủ các stage AI cần thiết
- publish chỉ được mark `published` khi kênh publish thật sự thành công

## Must-Read Docs First

- `docs/superpowers/specs/2026-04-14-system-wide-fail-closed-processing-design.md`
- `docs/superpowers/plans/2026-04-14-system-wide-fail-closed-processing-implementation.md`

## What Is Already Done

### 1. Failure metadata foundation

`ProcessedArticle` now has:

- `failure_stage`
- `failure_code`
- `failure_message`
- `failed_at`
- `retryable`

Related files:

- `src/core/models/processed_article.py`
- `alembic/versions/20260414_0008_add_processed_article_failure_metadata.py`

### 2. Claude + processor pipeline moved to fail-closed

Implemented:

- Claude provider failures now raise structured errors instead of returning fabricated summary/edit fallback text
- malformed standards/content-filter parser output no longer fails open
- processor pipeline stops at failing stage
- failed items remain in `status="processing"` with failure metadata
- success path clears failure metadata on later retry
- recheck failures are tracked under `failure_stage="recheck"`

Main files:

- `src/processors/clients/claude.py`
- `src/processors/pipeline.py`

### 3. Review queue is fail-closed

Implemented:

- `/reviews/pending` excludes articles with `failure_stage`
- approve/reject/edit block articles that have unresolved processing failures
- review UI shows field-level processing-failure notices separately from the real pending queue

Main files:

- `src/reviews/service.py`
- `src/web/ui_router.py`
- `src/web/templates/partials/reviews/queue_region.html`

### 4. Publish is fail-closed per channel

Implemented:

- XML/Telegram failure does not mark article published
- publish returns structured channel errors
- publish UI shows channel-specific failure messages inline

Main files:

- `src/publishers/service.py`
- `src/publishes/service.py`
- `src/publishes/schemas.py`
- `src/web/ui_router.py`

### 5. Field/Setup/Source visibility added

Implemented:

- Field Directory shows AI processing failure counts/summaries
- Setup readiness shows AI failure block
- Sources section shows recent collection/fetch failures

Main files:

- `src/web/ui_router.py`
- `src/web/templates/partials/fields/table.html`
- `src/web/templates/partials/fields/readiness_panel.html`
- `src/web/templates/partials/fields/sources_table.html`

## Critical Remaining Issue

The next task is not UI polish. It is pipeline correctness.

### Problem

The system still truncates article content before sending it to AI.

Current behavior still uses limited input sizes in Claude flow, so the system does **not yet satisfy** this requirement:

- lấy toàn bộ bài viết
- AI đọc toàn bộ bài viết
- AI tổng hợp nội dung chính
- AI tóm tắt thành 2-3 dòng

### Important user requirement

The next implementation must ensure:

- AI reads the full normalized article, not a short snippet
- `TÓM TẮT AI` is a true 2–3 line summary
- `NỘI DUNG BIÊN TẬP` is generated from full article understanding
- no `...` fabricated or truncated-looking output
- if the full article cannot be processed safely, fail closed and surface the error

## Files Most Relevant For Next Task

- `src/processors/clients/claude.py`
- `src/processors/pipeline.py`
- `src/core/config.py`
- `tests/test_claude_rate_limit_integration.py`
- `tests/test_policies.py`
- `tests/test_manager_flow_acceptance.py`

## Last Verified Status

### Full regression

```bash
.venv/bin/python -m pytest -q
```

Result:

- `265 passed, 1 warning`

### Focused regression after cleanup

```bash
.venv/bin/python -m pytest \
  tests/test_claude_rate_limit_integration.py \
  tests/test_review_api.py \
  tests/test_publish_api.py \
  tests/test_ui_field_setup_workspace.py \
  tests/test_ui_reviews_queue.py \
  tests/test_ui_publishes_workspace.py -q
```

Result:

- `53 passed, 1 warning`

### Lint

```bash
.venv/bin/python -m ruff check src tests
```

Last focused checks passed on the touched files during implementation.

## Warning Note

Remaining warning:

- `langchain_core` / `pydantic v1` compatibility warning on Python `3.14`

This warning is known and not the target of the current refactor.

## Guardrails For The Next Agent

Do not:

- reintroduce fallback summary/edit text
- allow parser ambiguity to pass as success
- move failed articles into `pending_review`
- mark publish success if a selected channel failed
- hide errors behind generic “works anyway” behavior

Do:

- use tests first
- implement the smallest correct patch for full-article AI input
- run focused tests first, then full regression
- preserve the fail-closed invariant everywhere
