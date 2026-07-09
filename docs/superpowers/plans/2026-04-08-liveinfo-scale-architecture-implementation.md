# LiveInfo Scale Architecture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hardening LiveInfo for large-scale operation by fixing DB query bottlenecks, adding resumable AI checkpoints, enforcing global LLM quotas, staggering automation fan-out, and replacing chatty Telegram moderation with aggregated alerts.

**Architecture:** Implement the upgrade in five phases, but preserve the current separation of concerns: `raw_articles` stays raw ingestion state, `processed_articles` stays derived processing/review/publish state. Phase 1 reduces DB and memory pressure first, then later phases build on that safer base for retries, quotas, scheduling, and operator alerts.

**Tech Stack:** Python 3.11+, FastAPI, Celery, Redis, PostgreSQL, Async SQLAlchemy 2.0, Alembic, pytest

---

## File Map

- Modify: `src/processors/pipeline.py`
  - Phase 1 DB pushdown for pending raw selection
  - Phase 2 checkpoint/resume state machine
- Modify: `src/processors/tasks.py`
  - Phase 3 Celery autoretry for quota failures
- Modify: `src/automation/tasks.py`
  - Phase 4 dispatch/stagger processing subtasks instead of inline processing loop
- Modify: `src/core/db.py`
  - Phase 1 DB gateway / PgBouncer-aware engine strategy
- Modify: `src/core/config.py`
  - Phase 1, 3, 4, 5 runtime settings
- Create: `src/core/rate_limit.py`
  - Phase 3 Redis Lua token bucket limiter and `RateLimitExceeded`
- Modify: `src/processors/clients/claude.py`
  - Phase 3 quota acquisition before API calls
- Modify: `src/core/celery_app.py`
  - Phase 4 scheduling changes
- Modify: `src/bots/handlers/commands.py`
  - Phase 5 aggregated alerts and production moderation restrictions
- Modify: `src/bots/bot.py`
  - Phase 5 command registration mode changes if needed
- Modify: `docker-compose.yml`
  - Phase 1 add PgBouncer
- Create: `alembic/versions/20260408_0006_scale_query_indexes.py`
  - Phase 1 DB indexes
- Create: `alembic/versions/20260408_0007_processing_checkpointing.py`
  - Phase 2 new checkpoint columns / constraints
- Modify: `tests/test_processors.py`
  - Phase 1 and Phase 2 processor behavior tests
- Modify: `tests/test_processor_tasks.py`
  - Phase 3 task autoretry tests
- Modify: `tests/test_automation_tasks.py`
  - Phase 4 dispatcher/stagger tests
- Modify: `tests/test_bot.py`
  - Phase 5 Telegram aggregation tests
- Create: `tests/test_rate_limit.py`
  - Phase 3 quota tests
- Create: `tests/test_db_query_shapes.py`
  - Phase 1 pending-raw query equivalence tests

### Task 1: Phase 1 query pushdown and index design

**Files:**
- Modify: `src/processors/pipeline.py`
- Create: `tests/test_db_query_shapes.py`
- Create: `alembic/versions/20260408_0006_scale_query_indexes.py`

- [ ] **Step 1: Write the failing pending-raw query tests**

Create `tests/test_db_query_shapes.py` with tests like:

```python
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.core.db import Base
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.processors import pipeline


@pytest.fixture
async def session() -> AsyncSession:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        yield db
    await engine.dispose()


async def _make_package(session: AsyncSession) -> Package:
    package = Package(name="Scale field", description="Scale test")
    session.add(package)
    await session.commit()
    await session.refresh(package)
    return package


async def _make_raw(session: AsyncSession, *, title: str, package_ids: list[int], published_at: datetime) -> RawArticle:
    article = RawArticle(
        title=title,
        url=f"https://example.com/{title}",
        raw_content=title,
        published_at=published_at,
        source="manual",
        source_type="rss",
        package_ids=package_ids,
        metadata_json={},
    )
    session.add(article)
    await session.commit()
    await session.refresh(article)
    return article


@pytest.mark.asyncio
async def test_load_pending_raw_articles_filters_by_package_and_excludes_processed(session: AsyncSession) -> None:
    package = await _make_package(session)
    other = await _make_package(session)
    now = datetime.now(timezone.utc)

    keep = await _make_raw(session, title="keep", package_ids=[package.id], published_at=now)
    processed = await _make_raw(session, title="processed", package_ids=[package.id], published_at=now - timedelta(minutes=1))
    await _make_raw(session, title="other", package_ids=[other.id], published_at=now - timedelta(minutes=2))

    session.add(
        ProcessedArticle(
            raw_article_id=processed.id,
            package_id=package.id,
            summary="done",
            edited_content="done",
            status="pending_review",
            standards_checked=False,
            standards_passed=None,
        )
    )
    await session.commit()

    rows = await pipeline._load_pending_raw_articles(session, package.id)

    assert [row.id for row in rows] == [keep.id]


@pytest.mark.asyncio
async def test_load_pending_raw_articles_orders_desc_and_applies_limit(session: AsyncSession) -> None:
    package = await _make_package(session)
    now = datetime.now(timezone.utc)
    newest = await _make_raw(session, title="newest", package_ids=[package.id], published_at=now)
    middle = await _make_raw(session, title="middle", package_ids=[package.id], published_at=now - timedelta(minutes=1))
    await _make_raw(session, title="oldest", package_ids=[package.id], published_at=now - timedelta(minutes=2))

    rows = await pipeline._load_pending_raw_articles(session, package.id, limit=2)

    assert [row.id for row in rows] == [newest.id, middle.id]
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_db_query_shapes.py -q
```

Expected: initial failures or missing-file failure until tests and implementation exist.

- [ ] **Step 3: Refactor `_load_pending_raw_articles()` to SQL pushdown**

In `src/processors/pipeline.py`, replace the current load-all approach with SQL like:

```python
from sqlalchemy import exists, func, literal, or_, select


async def _load_pending_raw_articles(
    session: AsyncSession,
    package_id: int,
    *,
    limit: int | None = None,
) -> list[RawArticle]:
    processed_exists = (
        select(literal(1))
        .where(
            ProcessedArticle.package_id == package_id,
            ProcessedArticle.raw_article_id == RawArticle.id,
        )
        .exists()
    )

    effective_timestamp = func.coalesce(RawArticle.published_at, RawArticle.collected_at)
    query = (
        select(RawArticle)
        .where(
            RawArticle.package_ids.contains([package_id]),
            ~processed_exists,
        )
        .order_by(effective_timestamp.desc(), RawArticle.id.desc())
    )
    if limit is not None and limit > 0:
        query = query.limit(limit)
    return list((await session.scalars(query)).all())
```

Also replace `_package_has_unprocessed_raw_articles()` with an `EXISTS` form instead of loading rows.

- [ ] **Step 4: Add the index migration**

Create `alembic/versions/20260408_0006_scale_query_indexes.py` with logic like:

```python
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20260408_0006"
down_revision = "20260407_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_raw_articles_package_ids_gin",
        "raw_articles",
        ["package_ids"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_index(
        "ix_processed_articles_package_raw",
        "processed_articles",
        ["package_id", "raw_article_id"],
        unique=False,
    )
    op.create_index(
        "ix_processed_articles_status_package",
        "processed_articles",
        ["status", "package_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_processed_articles_status_package", table_name="processed_articles")
    op.drop_index("ix_processed_articles_package_raw", table_name="processed_articles")
    op.drop_index("ix_raw_articles_package_ids_gin", table_name="raw_articles")
```

- [ ] **Step 5: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_db_query_shapes.py tests/test_processors.py -q
```

Expected: the new query tests pass and existing processor tests still pass.

### Task 2: Phase 1 PgBouncer-ready DB gateway

**Files:**
- Modify: `src/core/config.py`
- Modify: `src/core/db.py`
- Modify: `docker-compose.yml`

- [ ] **Step 1: Add DB gateway settings**

Extend `src/core/config.py` with fields like:

```python
database_url_direct: str = Field(default="", alias="DATABASE_URL_DIRECT")
database_url_pgbouncer: str = Field(default="", alias="DATABASE_URL_PGBOUNCER")
database_use_pgbouncer: bool = Field(default=False, alias="DATABASE_USE_PGBOUNCER")
database_app_pool_size: int = Field(default=5, alias="DATABASE_APP_POOL_SIZE")
database_app_max_overflow: int = Field(default=5, alias="DATABASE_APP_MAX_OVERFLOW")
database_pool_pre_ping: bool = Field(default=True, alias="DATABASE_POOL_PRE_PING")
```

- [ ] **Step 2: Split app-safe and worker-safe engine construction**

Refactor `src/core/db.py` so the worker-safe path stays conservative while allowing PgBouncer-aware configuration:

```python
from sqlalchemy.pool import NullPool


def _resolved_database_url() -> str:
    if settings.database_use_pgbouncer and settings.database_url_pgbouncer.strip():
        return settings.database_url_pgbouncer
    if settings.database_url_direct.strip():
        return settings.database_url_direct
    return settings.database_url


engine = create_async_engine(
    _resolved_database_url(),
    echo=False,
    future=True,
    poolclass=NullPool,
    pool_pre_ping=settings.database_pool_pre_ping,
)
```

Keep worker safety first; do not switch Celery workers to a regular asyncpg pool in this task.

- [ ] **Step 3: Add PgBouncer service in compose**

Update `docker-compose.yml` with a `pgbouncer` service and route app/worker env through it, for example:

```yaml
  pgbouncer:
    image: edoburu/pgbouncer:1.23.1
    container_name: liveinfo-pgbouncer
    environment:
      DB_USER: ${POSTGRES_USER:-postgres}
      DB_PASSWORD: ${POSTGRES_PASSWORD:-postgres}
      DB_HOST: postgres
      DB_NAME: ${POSTGRES_DB:-liveinfo}
      POOL_MODE: transaction
      MAX_CLIENT_CONN: 300
      DEFAULT_POOL_SIZE: 20
    depends_on:
      postgres:
        condition: service_healthy
    ports:
      - "6432:5432"
```

Then set compose envs like:

```yaml
      DATABASE_URL_PGBOUNCER: postgresql+asyncpg://postgres:postgres@pgbouncer:5432/liveinfo
      DATABASE_USE_PGBOUNCER: "true"
```

- [ ] **Step 4: Verify compose and migration path**

Run:

```bash
docker compose config >/tmp/liveinfo-compose.out && tail -n 40 /tmp/liveinfo-compose.out
```

Expected: valid compose config with `pgbouncer` service rendered.

### Task 3: Phase 2 checkpointable processing state

**Files:**
- Modify: `src/core/models/processed_article.py`
- Create: `alembic/versions/20260408_0007_processing_checkpointing.py`
- Modify: `src/processors/pipeline.py`
- Modify: `tests/test_processors.py`

- [ ] **Step 1: Write failing resumability tests**

Add tests like:

```python
@pytest.mark.asyncio
async def test_process_package_resumes_from_existing_processing_summary(session: AsyncSession) -> None:
    package = await _create_package(session, apply_standards=False, minimum_priority_score=0)
    raw = await _create_raw_article(
        session,
        package.id,
        title="Resume article",
        published_at=datetime.now(timezone.utc) - timedelta(minutes=5),
    )
    session.add(
        ProcessedArticle(
            raw_article_id=raw.id,
            package_id=package.id,
            summary="cached summary",
            edited_content="",
            status="processing",
            processing_stage="summary_done",
            standards_checked=False,
            standards_passed=None,
        )
    )
    await session.commit()

    client = RecordingClaudeClient()
    result = await pipeline.process_package(session, package.id, claude_client=client)

    assert result["saved"] == 1
    assert client.summarize_content == []
```
```

- [ ] **Step 2: Run resumability tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_processors.py -k "processing_summary or processing_edit" -q
```

Expected: failures because checkpoint fields and resume logic do not exist yet.

- [ ] **Step 3: Extend `ProcessedArticle` for checkpoint state**

Update `src/core/models/processed_article.py` to add columns such as:

```python
processing_stage: Mapped[str | None] = mapped_column(String(40), nullable=True)
processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
processing_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
```

Create migration `20260408_0007_processing_checkpointing.py` to add these columns.

- [ ] **Step 4: Implement resumable state machine in `process_package()`**

Refactor selected-candidate processing so each raw article gets or loads a `ProcessedArticle(status="processing")`, then commits after each paid step. Structure the code into helpers such as:

```python
async def _get_or_create_processing_record(...): ...
async def _persist_summary_checkpoint(...): ...
async def _persist_standards_checkpoint(...): ...
async def _persist_edit_checkpoint(...): ...
async def _finalize_processing_record(...): ...
```

At minimum:
- create/load processing row
- if summary already exists, skip summary API call
- if standards result already exists, skip standards API call
- if edited content already exists, skip edit API call
- finalize to `pending_review` or `rejected`

- [ ] **Step 5: Run processor tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_processors.py -q
```

Expected: checkpoint tests and existing processor tests pass.

### Task 4: Phase 3 global Redis rate limiter and Celery autoretry

**Files:**
- Create: `src/core/rate_limit.py`
- Modify: `src/processors/clients/claude.py`
- Modify: `src/processors/tasks.py`
- Modify: `src/core/config.py`
- Create: `tests/test_rate_limit.py`
- Modify: `tests/test_processor_tasks.py`

- [ ] **Step 1: Write failing rate-limit tests**

Create `tests/test_rate_limit.py` with tests like:

```python
from src.core.rate_limit import RateLimitExceeded


def test_rate_limit_denies_when_bucket_empty(fake_redis) -> None:
    limiter = RedisTokenBucketLimiter(fake_redis, rpm=1, tpm=100)
    assert limiter.acquire(request_tokens=50) is True
    with pytest.raises(RateLimitExceeded):
        limiter.acquire(request_tokens=60)
```

Add a Celery task test in `tests/test_processor_tasks.py` asserting `process_package` retries on `RateLimitExceeded`.

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_rate_limit.py tests/test_processor_tasks.py -q
```

Expected: failures because limiter and retry policy do not exist yet.

- [ ] **Step 3: Implement Redis Lua limiter**

Create `src/core/rate_limit.py`:

```python
from __future__ import annotations

import redis


class RateLimitExceeded(Exception):
    pass


TOKEN_BUCKET_LUA = """
-- simplified token bucket script here
"""


class RedisTokenBucketLimiter:
    def __init__(self, redis_url: str, *, rpm: int, tpm: int) -> None:
        self.client = redis.Redis.from_url(redis_url)
        self.rpm = rpm
        self.tpm = tpm

    def acquire(self, *, request_tokens: int) -> None:
        allowed = self.client.eval(TOKEN_BUCKET_LUA, 2, "liveinfo:rpm", "liveinfo:tpm", self.rpm, self.tpm, request_tokens)
        if int(allowed) != 1:
            raise RateLimitExceeded("Global AI quota exhausted")
```

- [ ] **Step 4: Acquire quota before Claude calls**

Inject limiter usage into `src/processors/clients/claude.py` before `_client.messages.create(...)`.

- [ ] **Step 5: Enable autoretry in `src/processors/tasks.py`**

Update Celery task decorators roughly like:

```python
@celery_app.task(
    name="processors.process_package",
    autoretry_for=(RateLimitExceeded,),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={"max_retries": 6},
)
```

- [ ] **Step 6: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_rate_limit.py tests/test_processor_tasks.py tests/test_processors.py -q
```

Expected: rate limiter and task retry tests pass without regressing processor behavior.

### Task 5: Phase 4 dispatcher-based staggered processing

**Files:**
- Modify: `src/automation/tasks.py`
- Modify: `src/core/celery_app.py`
- Modify: `src/core/config.py`
- Modify: `tests/test_automation_tasks.py`

- [ ] **Step 1: Write failing dispatcher tests**

Add tests in `tests/test_automation_tasks.py` asserting that automation dispatches `process_package.apply_async(countdown=...)` instead of processing inline.

```python
def test_collect_and_process_dispatches_staggered_package_subtasks(monkeypatch):
    dispatched = []
    monkeypatch.setattr("src.automation.tasks.process_package.delay", lambda package_id: dispatched.append(package_id))
```

Use a more realistic `apply_async` recorder with countdown assertions.

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_automation_tasks.py -q
```

Expected: failures because automation still processes inline.

- [ ] **Step 3: Refactor automation to dispatch subtasks**

Change `src/automation/tasks.py` so it dispatches package subtasks:

```python
from random import uniform
from src.processors.tasks import process_package

for index, package_id in enumerate(package_ids):
    countdown = round(index * settings.automation_stagger_base_seconds + uniform(0.1, 1.5), 2)
    process_package.apply_async(kwargs={"package_id": int(package_id)}, countdown=countdown)
```

Return summary fields like `dispatched_packages` instead of inline processed totals.

- [ ] **Step 4: Update beat/task config if needed**

Add config settings in `src/core/config.py` for stagger base/jitter and update task expectations in `src/core/celery_app.py` if the response shape changes.

- [ ] **Step 5: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_automation_tasks.py tests/test_processors.py -q
```

Expected: automation tests pass and processor tasks remain compatible.

### Task 6: Phase 5 Telegram aggregated alerts and moderation restriction

**Files:**
- Modify: `src/bots/handlers/commands.py`
- Modify: `src/bots/bot.py`
- Modify: `src/core/config.py`
- Modify: `tests/test_bot.py`

- [ ] **Step 1: Write failing bot tests**

Add tests in `tests/test_bot.py` for:
- aggregated pending alert message
- production mode rejection of direct approve/reject/edit commands

```python
async def test_pending_command_sends_aggregate_summary_in_production(...):
    ...
    assert "Có" in sent_text
    assert "bài chờ duyệt" in sent_text

async def test_approve_command_disabled_in_production(...):
    ...
    assert "dashboard" in sent_text.lower()
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_bot.py -k "aggregate or disabled_in_production" -q
```

Expected: failures because chatty moderation is still enabled.

- [ ] **Step 3: Add bot mode settings**

Extend `src/core/config.py` with flags like:

```python
telegram_aggregated_alerts_only: bool = Field(default=False, alias="TELEGRAM_AGGREGATED_ALERTS_ONLY")
telegram_alert_interval_minutes: int = Field(default=30, alias="TELEGRAM_ALERT_INTERVAL_MINUTES")
```

- [ ] **Step 4: Implement aggregate summary behavior**

Refactor `pending_command()` in `src/bots/handlers/commands.py` to produce an aggregate summary in production mode:

```python
if settings.telegram_aggregated_alerts_only:
    await message.answer(f"Co {len(articles)} bai cho duyet tren {len(package_ids)} field.")
    return
```

Restrict `approve_command`, `reject_command`, and `edit_command` behind that config with a dashboard-first message.

- [ ] **Step 5: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_bot.py -q
```

Expected: aggregate alert behavior and command restrictions are covered and passing.

### Task 7: Full integration verification after all phases

**Files:**
- Verify runtime against all touched files and services

- [ ] **Step 1: Run focused architecture suite**

Run:

```bash
.venv/bin/python -m pytest \
  tests/test_db_query_shapes.py \
  tests/test_processors.py \
  tests/test_rate_limit.py \
  tests/test_processor_tasks.py \
  tests/test_automation_tasks.py \
  tests/test_bot.py -q
```

Expected: all new scale-hardening tests pass.

- [ ] **Step 2: Run lint on touched files**

Run:

```bash
.venv/bin/ruff check \
  src/processors/pipeline.py \
  src/processors/tasks.py \
  src/automation/tasks.py \
  src/core/db.py \
  src/core/config.py \
  src/core/rate_limit.py \
  src/processors/clients/claude.py \
  src/core/celery_app.py \
  src/bots/handlers/commands.py \
  src/bots/bot.py \
  tests/test_db_query_shapes.py \
  tests/test_processors.py \
  tests/test_rate_limit.py \
  tests/test_processor_tasks.py \
  tests/test_automation_tasks.py \
  tests/test_bot.py
```

Expected: `All checks passed!`

- [ ] **Step 3: Apply migrations and rebuild runtime**

Run:

```bash
docker compose up -d --build --force-recreate app celery-worker celery-beat telegram-bot pgbouncer
docker exec liveinfo-app alembic upgrade head
```

Expected: services start, migrations apply successfully.

- [ ] **Step 4: Verify real-data field 40 runtime behavior**

Run:

```bash
docker exec liveinfo-app python3 -c "from src.automation.tasks import collect_and_process_active_packages; r = collect_and_process_active_packages.delay(); print(r.id)"
docker logs --since=5m liveinfo-celery-worker | tail -n 300
curl -s "http://localhost:8000/reviews/pending?field_id=40" | python3 -m json.tool
curl -s http://localhost:8000/ops/costs/summary | python3 -m json.tool
```

Expected:
- DB-backed pending-raw selection works
- checkpointing prevents repeated paid steps on retry scenarios
- rate limiter behavior is visible in logs without worker sleeping in-place
- dispatcher fans out package processing with staggered scheduling
- pending review content remains clean
- Telegram behavior is aggregate-focused when production flag is on
