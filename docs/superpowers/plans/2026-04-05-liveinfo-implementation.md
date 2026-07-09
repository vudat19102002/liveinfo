# LiveInfo Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Xây dựng pipeline LiveInfo 6 bước (Step0–5) theo spec, sẵn sàng chạy dev/prod với FastAPI, Celery, aiogram bot, LangGraph discovery, Claude processing, xuất XML.

**Architecture:** Modular monolith với các tiến trình API, Celery worker/beat, bot. Postgres+SQLAlchemy/Alembic, Redis cho queue/lock, structlog JSON, Celery tasks orchestrate collectors → processors → publishers. AI discovery qua LangGraph + Perplexity/Grok, AI processing dùng Claude. Xuất XML bằng Jinja2 template.

**Tech Stack:** Python 3.11, FastAPI, SQLAlchemy 2.0, Alembic, Celery+Redis, LangGraph, anthropic, httpx, aiogram 3, feedparser, tweepy/atproto stubs, Jinja2, pytest/pytest-asyncio.

---

### Task 1: Khung packages (schemas/service/router) & import Excel (Step0)

**Files:**
- Create: `src/packages/schemas.py`
- Create: `src/packages/service.py`
- Update: `src/packages/router.py`
- Update: `src/main.py`
- Update: `tests/test_packages_excel.py`

- [ ] **Step 1: Viết test thất bại cho import Excel/upsert**
```python
# tests/test_packages_excel.py
import pytest
from httpx import AsyncClient
from src.main import app

@pytest.mark.asyncio
async def test_import_excel_upsert(monkeypatch, tmp_path):
    # fake db session + service mocked
    ...
```
(Expected: test chưa pass do chưa có endpoint)

- [ ] **Step 2: Thêm schemas Pydantic**
```python
# src/packages/schemas.py
from pydantic import BaseModel

class PackageBase(BaseModel):
    name: str
    description: str
    keywords: str | None = None
    collect_schedule: str | None = None
    length_requirement: int | None = None
    apply_standards: bool = False
    is_active: bool = True

class PackageCreate(PackageBase):
    pass

class PackageUpdate(BaseModel):
    collect_schedule: str | None = None
    length_requirement: int | None = None
    apply_standards: bool | None = None
    is_active: bool | None = None

class PackageOut(PackageBase):
    id: int
    class Config: from_attributes = True

class PackageSourceCreate(BaseModel):
    source_type: str
    source_url: str
    source_name: str | None = None
    discovered_by_ai: bool = False
    is_active: bool = True

class PackageSourceOut(PackageSourceCreate):
    id: int
    package_id: int
    class Config: from_attributes = True
```

- [ ] **Step 3: Service import Excel & upsert**
```python
# src/packages/service.py
import openpyxl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.models import Package, PackageSource

EXCEL_DEFAULT = "/Users/rolex1509/Library/CloudStorage/OneDrive-Mobifone/LiveInfo/yeu cau.xlsx"

VALID_SOURCE_TYPES = {"rss", "twitter", "bluesky", "newdatas", "ai_discovered"}

async def import_excel(session: AsyncSession, file_path: str | None = None) -> int:
    path = file_path or EXCEL_DEFAULT
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    created_or_updated = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        _, name, desc = row[:3]
        if not name or not desc:
            continue
        pkg = await session.scalar(select(Package).where(Package.name == name.strip()))
        if pkg:
            pkg.description = desc
        else:
            pkg = Package(name=name.strip(), description=desc)
            session.add(pkg)
        created_or_updated += 1
    await session.commit()
    return created_or_updated
```

- [ ] **Step 4: Router endpoints**
```python
# src/packages/router.py
from fastapi import APIRouter, Depends, Body
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.db import get_db_session
from src.packages import service, schemas

router = APIRouter(prefix="/packages", tags=["packages"])

@router.post("/import-excel")
async def import_excel(file_path: str | None = None, session: AsyncSession = Depends(get_db_session)):
    count = await service.import_excel(session, file_path)
    return {"imported": count}
```
(Add CRUD update fields, package_sources add/deactivate, etc.)

- [ ] **Step 5: Đăng ký router**
```python
# src/main.py
from src.packages.router import router as packages_router
app.include_router(packages_router)
```

- [ ] **Step 6: Chạy test (dự kiến fail nếu chưa mock db); sau khi service hoàn chỉnh, test phải pass**
Run: `pytest tests/test_packages_excel.py -q`


### Task 2: CRUD package & package_sources, validation

**Files:**
- Update: `src/packages/schemas.py`
- Update: `src/packages/service.py`
- Update: `src/packages/router.py`
- Update: `tests/test_packages_excel.py`

- [ ] **Step 1: Thêm test cho CRUD và validation source_type** (use fastapi test client, async db fixture).
- [ ] **Step 2: Service functions create/update package, update fields (collect_schedule, apply_standards, length_requirement, is_active).**
- [ ] **Step 3: Service add/update/deactivate package_source với validate source_type ∈ VALID_SOURCE_TYPES.**
- [ ] **Step 4: Router endpoints**
  - POST `/packages/` create
  - PATCH `/packages/{id}` update
  - GET `/packages/` list
  - POST `/packages/{id}/sources` add/update
  - PATCH `/packages/{id}/sources/{sid}/deactivate`
- [ ] **Step 5: Tests pass**
Run: `pytest tests/test_packages_excel.py -q`


### Task 3: Collectors & AI discovery (Step1+2)

**Files:**
- Create: `src/collectors/schemas.py`
- Create: `src/collectors/adapters/rss.py`
- Create: `src/collectors/adapters/twitter.py`
- Create: `src/collectors/adapters/bluesky.py`
- Create: `src/collectors/adapters/newdatas.py`
- Create: `src/collectors/orchestrator.py`
- Create: `src/collectors/langgraph_flow.py`
- Update: `src/collectors/tasks.py`
- Update: `src/core/config.py` (timeouts)
- Update: `tests/test_collectors.py`

- [ ] **Step 1: Viết test cho filter 24h, dedup URL, persist AI sources, orchestrator happy path**
```python
# tests/test_collectors.py
import pytest
from src.collectors.utils import filter_recent_24h, dedup_urls
```

- [ ] **Step 2: Utils**
```python
# src/collectors/utils.py
from datetime import datetime, timedelta, timezone

def filter_recent_24h(items, now=None):
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=24)
    return [i for i in items if (i.get("published_at") or now) >= cutoff]
```

- [ ] **Step 3: Adapters**
  - RSS via feedparser (async wrapper with anyio.to_thread)
  - Twitter/Bluesky/Newdatas stubs return [] with warning if no credentials

- [ ] **Step 4: LangGraph flow** (discover → rank → persist) using Perplexity/Grok client (httpx async, timeout 10s, retry 2).

- [ ] **Step 5: Orchestrator**
```python
# src/collectors/orchestrator.py
async def collect_for_package(session, package):
    sources = manual + ai_discovered
    items = []
    for src in sources:
        items += await adapter_map[src.source_type].collect(src)
    items = filter_recent_24h(items)
    items = dedup_urls(items)
    # persist raw_articles (url unique)
```

- [ ] **Step 6: Celery tasks**
```python
# src/collectors/tasks.py
@celery_app.task(name="collectors.collect_package")
def collect_package(package_id: int):
    ...
```

- [ ] **Step 7: Tests**
Run: `pytest tests/test_collectors.py -q`


### Task 4: AI processing pipeline (Step3)

**Files:**
- Create: `src/processors/pipeline.py`
- Create: `src/processors/clients/claude.py`
- Create: `src/processors/selector.py`
- Update: `src/processors/tasks.py`
- Update: `tests/test_processors.py`

- [ ] **Step 1: Tests** for reject flow, standards skip, top 3-4 selection, state transitions.
- [ ] **Step 2: Claude client wrapper (anthropic) with timeout/retry; functions summarize, edit.**
- [ ] **Step 3: Standards checker** using user_standards of package; if apply_standards False -> skip.
- [ ] **Step 4: Pipeline orchestrator**: for each raw_article, run summarize -> standards -> edit -> save processed_article pending_review or rejected; compute length_chars.
- [ ] **Step 5: Selector** pick top 3-4 processed by score.
- [ ] **Step 6: Celery tasks process_package, process_all_ready_packages.**
- [ ] **Step 7: Tests pass**
Run: `pytest tests/test_processors.py -q`


### Task 5: Telegram bot (Step4)

**Files:**
- Create: `src/bots/bot.py`
- Create: `src/bots/handlers/commands.py`
- Update: `src/bots/__init__.py`
- Update: `tests/test_bot.py`

- [ ] **Step 1: Tests** for pending/approve/reject/edit/stats handlers (mock DB).
- [ ] **Step 2: Bot setup** aiogram 3 with whitelist chat ids.
- [ ] **Step 3: Handlers update processed_articles status and content; use structlog context.**
- [ ] **Step 4: Entry script to run bot (can be invoked in separate container).**
- [ ] **Step 5: Tests pass**
Run: `pytest tests/test_bot.py -q`


### Task 6: XML publisher (Step5)

**Files:**
- Create: `src/publishers/template.xml.j2`
- Create: `src/publishers/service.py`
- Update: `src/publishers/tasks.py`
- Update: `tests/test_publisher.py`

- [ ] **Step 1: Tests** for XML rendering (compare key tags) + state transition to published.
- [ ] **Step 2: Jinja2 template theo mẫu TTXVN (fields UpdatePlugContent...Menu).**
- [ ] **Step 3: Service generate_xml(processed_article) -> str; write_to_file(dir, filename).**
- [ ] **Step 4: Task publish_approved** reads approved not published, render, write file, update status.
- [ ] **Step 5: Tests pass**
Run: `pytest tests/test_publisher.py -q`


### Task 7: Cross-cutting (logging, errors, idempotency, config, alembic)

**Files:**
- Create: `src/core/exceptions.py`
- Update: `src/core/logging_config.py`
- Update: `src/core/config.py`
- Update: `src/core/celery_app.py`
- Update: `src/core/models/__init__.py`
- Update: `alembic/versions/20260405_0001_initial_schema.py` (if needed minor tweaks)
- Update: `tests/test_utils.py`

- [ ] **Step 1: Exception classes + error mapping.**
- [ ] **Step 2: structlog context helpers (bind package_id/raw_article_id/processed_article_id/task_id).**
- [ ] **Step 3: Idempotency helper (Redis setex key).**
- [ ] **Step 4: Config add timeouts/retries defaults.**
- [ ] **Step 5: Ensure models __init__ exports all ORM classes.**
- [ ] **Step 6: Tests for utils/idempotency.**
Run: `pytest tests/test_utils.py -q`


### Task 8: Wiring & smoke tests

**Files:**
- Update: `src/main.py` (include routers), `docker-compose.yml` (ensure bot/beat commands), maybe `Dockerfile` if needed.
- Update: `tests/test_health.py`

- [ ] **Step 1: Add routers/tasks registrations, ensure imports.**
- [ ] **Step 2: Add basic health test for FastAPI.**
- [ ] **Step 3: Run full test suite.**
Run: `pytest -q`


### Self-review checklist
- [ ] Mỗi yêu cầu trong spec được map vào một task ở trên.
- [ ] Không còn placeholder/"..." trong code mẫu steps.
- [ ] Tên hàm/kiểu nhất quán giữa tasks.

