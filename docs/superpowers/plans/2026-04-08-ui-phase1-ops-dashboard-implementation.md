# UI Phase 1 Ops Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first LiveInfo web UI slice with a reusable base layout under `/ui/...` and an Ops Dashboard page that renders real ops data using Jinja2, TailwindCSS, and HTMX.

**Architecture:** Add a dedicated server-rendered UI router under `src/web/ui_router.py`, mount it in the FastAPI app, and introduce Jinja2 templates under `src/web/templates/`. Render `/ui/ops` as a full page extending `base.html`, and expose HTMX partial routes for independently refreshable dashboard blocks. Keep the implementation strictly server-rendered and utility-first, with no custom CSS files and no custom JavaScript beyond HTMX.

**Tech Stack:** FastAPI, Jinja2, TailwindCSS via CDN, HTMX, pytest

---

## File Map

### New files to create

- `src/web/__init__.py`
  - package marker for UI router module
- `src/web/ui_router.py`
  - server-rendered page routes and HTMX partial routes for `/ui/...`
- `src/web/templates/base.html`
  - shared layout shell with navigation menu for five workspaces
- `src/web/templates/ops/dashboard.html`
  - full Ops Dashboard page extending `base.html`
- `src/web/templates/partials/ops/health.html`
  - HTMX-rendered System Health block
- `src/web/templates/partials/ops/top_metrics.html`
  - HTMX-rendered Top-line Metrics block
- `src/web/templates/partials/ops/queue_overview.html`
  - HTMX-rendered Queue Overview block
- `src/web/templates/partials/ops/cost_summary.html`
  - HTMX-rendered Cost Summary block
- `tests/test_ui_ops_dashboard.py`
  - route-level UI tests for page and partial endpoints

### Existing files to modify

- `src/main.py`
  - mount the new UI router

## Task 1: Add UI router package and route-level tests

**Files:**
- Create: `src/web/__init__.py`
- Create: `src/web/ui_router.py`
- Modify: `src/main.py`
- Create: `tests/test_ui_ops_dashboard.py`

- [ ] **Step 1: Write the failing UI route tests**

Create `tests/test_ui_ops_dashboard.py` with tests covering:

```python
from httpx import AsyncClient


async def test_ui_root_redirects_to_ops_dashboard(client: AsyncClient) -> None:
    response = await client.get("/ui/", follow_redirects=False)
    assert response.status_code in {302, 307}
    assert response.headers["location"] == "/ui/ops"


async def test_ui_ops_page_returns_html(client: AsyncClient) -> None:
    response = await client.get("/ui/ops")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]


async def test_ui_ops_partial_routes_return_html(client: AsyncClient) -> None:
    for path in [
        "/ui/partials/ops/health",
        "/ui/partials/ops/top-metrics",
        "/ui/partials/ops/queue-overview",
        "/ui/partials/ops/cost-summary",
    ]:
        response = await client.get(path)
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py -q
```

Expected: FAIL because `/ui/...` routes do not exist yet.

- [ ] **Step 3: Add minimal UI router and mount it**

Create `src/web/ui_router.py` with a minimal router and placeholder HTML responses so the tests can pass first:

```python
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, RedirectResponse

router = APIRouter(prefix="/ui", tags=["ui"])


@router.get("/")
async def ui_root() -> RedirectResponse:
    return RedirectResponse(url="/ui/ops")


@router.get("/ops")
async def ui_ops() -> HTMLResponse:
    return HTMLResponse("<html><body>Ops Dashboard</body></html>")


@router.get("/partials/ops/health")
async def ui_ops_health() -> HTMLResponse:
    return HTMLResponse("<div>health</div>")


@router.get("/partials/ops/top-metrics")
async def ui_ops_top_metrics() -> HTMLResponse:
    return HTMLResponse("<div>top metrics</div>")


@router.get("/partials/ops/queue-overview")
async def ui_ops_queue_overview() -> HTMLResponse:
    return HTMLResponse("<div>queue overview</div>")


@router.get("/partials/ops/cost-summary")
async def ui_ops_cost_summary() -> HTMLResponse:
    return HTMLResponse("<div>cost summary</div>")
```

Update `src/main.py`:

```python
from src.web.ui_router import router as ui_router

app.include_router(ui_router)
```

- [ ] **Step 4: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py -q
```

Expected: PASS with minimal route placeholders.

## Task 2: Introduce Jinja2 template rendering and base layout shell

**Files:**
- Modify: `src/web/ui_router.py`
- Create: `src/web/templates/base.html`
- Create: `src/web/templates/ops/dashboard.html`

- [ ] **Step 1: Write the failing layout test**

Extend `tests/test_ui_ops_dashboard.py` with:

```python
async def test_ui_ops_page_contains_navigation_and_dashboard_shell(client: AsyncClient) -> None:
    response = await client.get("/ui/ops")
    body = response.text

    assert "Ops Dashboard" in body
    assert "Moderation Queue" in body
    assert "Field Setup" in body
    assert "Policy Engine" in body
    assert "Publish Workspace" in body
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py -q
```

Expected: FAIL because placeholder HTML does not contain the required layout/navigation.

- [ ] **Step 3: Add template engine and base shell**

Update `src/web/ui_router.py` to use `Jinja2Templates`:

```python
from pathlib import Path
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(BASE_DIR / "templates"))

router = APIRouter(prefix="/ui", tags=["ui"])


@router.get("/")
async def ui_root() -> RedirectResponse:
    return RedirectResponse(url="/ui/ops")


@router.get("/ops")
async def ui_ops(request: Request):
    return TEMPLATES.TemplateResponse(
        request,
        "ops/dashboard.html",
        {
            "page_title": "Ops Dashboard",
            "nav_items": [
                {"label": "Ops Dashboard", "href": "/ui/ops", "active": True},
                {"label": "Moderation Queue", "href": "/ui/reviews", "active": False},
                {"label": "Field Setup", "href": "/ui/fields", "active": False},
                {"label": "Policy Engine", "href": "/ui/policy", "active": False},
                {"label": "Publish Workspace", "href": "/ui/publishes", "active": False},
            ],
        },
    )
```

Create `src/web/templates/base.html` with:

```html
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{{ page_title or "LiveInfo UI" }}</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://unpkg.com/htmx.org@1.9.12"></script>
  </head>
  <body class="min-h-screen bg-gray-50 text-gray-900">
    <div class="min-h-screen lg:grid lg:grid-cols-[240px_minmax(0,1fr)]">
      <aside class="border-b border-gray-200 bg-white lg:min-h-screen lg:border-b-0 lg:border-r">
        <div class="px-4 py-4 border-b border-gray-200">
          <div class="text-lg font-semibold tracking-tight">LiveInfo</div>
          <div class="text-sm text-gray-500">Enterprise Control Plane</div>
        </div>
        <nav class="p-3 space-y-1">
          {% for item in nav_items %}
          <a
            href="{{ item.href }}"
            class="block rounded-md px-3 py-2 text-sm font-medium {% if item.active %}bg-gray-900 text-white{% else %}text-gray-700 hover:bg-gray-100{% endif %}"
          >
            {{ item.label }}
          </a>
          {% endfor %}
        </nav>
      </aside>
      <main class="p-4 lg:p-6">
        {% block content %}{% endblock %}
      </main>
    </div>
  </body>
</html>
```

Create `src/web/templates/ops/dashboard.html` with:

```html
{% extends "base.html" %}

{% block content %}
<div class="space-y-6">
  <header>
    <h1 class="text-2xl font-semibold tracking-tight">Ops Dashboard</h1>
    <p class="mt-1 text-sm text-gray-600">Realtime operational visibility for LiveInfo.</p>
  </header>
</div>
{% endblock %}
```

- [ ] **Step 4: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py -q
```

Expected: page contains the five navigation items and dashboard shell.

## Task 3: Build Ops Dashboard block containers with HTMX wiring

**Files:**
- Modify: `src/web/templates/ops/dashboard.html`
- Create: `src/web/templates/partials/ops/health.html`
- Create: `src/web/templates/partials/ops/top_metrics.html`
- Create: `src/web/templates/partials/ops/queue_overview.html`
- Create: `src/web/templates/partials/ops/cost_summary.html`

- [ ] **Step 1: Write the failing dashboard block test**

Extend `tests/test_ui_ops_dashboard.py` with:

```python
async def test_ui_ops_page_contains_four_dashboard_blocks(client: AsyncClient) -> None:
    response = await client.get("/ui/ops")
    body = response.text

    assert 'id="ops-health-block"' in body
    assert 'id="ops-top-metrics-block"' in body
    assert 'id="ops-queue-overview-block"' in body
    assert 'id="ops-cost-summary-block"' in body
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py -q
```

Expected: FAIL because the page shell does not yet render the four dashboard block containers.

- [ ] **Step 3: Add HTMX-driven dashboard containers and partial templates**

Update `src/web/templates/ops/dashboard.html` to include the four blocks:

```html
{% extends "base.html" %}

{% block content %}
<div class="space-y-6">
  <header>
    <h1 class="text-2xl font-semibold tracking-tight">Ops Dashboard</h1>
    <p class="mt-1 text-sm text-gray-600">Realtime operational visibility for LiveInfo.</p>
  </header>

  <section id="ops-health-block"
           hx-get="/ui/partials/ops/health"
           hx-trigger="load"
           hx-target="this"
           hx-swap="outerHTML">
    <div class="rounded-lg border border-gray-200 bg-white p-4 text-sm text-gray-500">Loading system health...</div>
  </section>

  <section id="ops-top-metrics-block"
           hx-get="/ui/partials/ops/top-metrics"
           hx-trigger="load"
           hx-target="this"
           hx-swap="outerHTML">
    <div class="rounded-lg border border-gray-200 bg-white p-4 text-sm text-gray-500">Loading top-line metrics...</div>
  </section>

  <section id="ops-queue-overview-block"
           hx-get="/ui/partials/ops/queue-overview"
           hx-trigger="load"
           hx-target="this"
           hx-swap="outerHTML">
    <div class="rounded-lg border border-gray-200 bg-white p-4 text-sm text-gray-500">Loading queue overview...</div>
  </section>

  <section id="ops-cost-summary-block"
           hx-get="/ui/partials/ops/cost-summary"
           hx-trigger="load"
           hx-target="this"
           hx-swap="outerHTML">
    <div class="rounded-lg border border-gray-200 bg-white p-4 text-sm text-gray-500">Loading cost summary...</div>
  </section>
</div>
{% endblock %}
```

Create placeholder partial templates with the same section IDs and semantic headings.

- [ ] **Step 4: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py -q
```

Expected: page contains all four dashboard block containers.

## Task 4: Connect UI partials to real ops data

**Files:**
- Modify: `src/web/ui_router.py`
- Modify: `src/web/templates/partials/ops/health.html`
- Modify: `src/web/templates/partials/ops/top_metrics.html`
- Modify: `src/web/templates/partials/ops/queue_overview.html`
- Modify: `src/web/templates/partials/ops/cost_summary.html`

- [ ] **Step 1: Write the failing data rendering tests**

Extend `tests/test_ui_ops_dashboard.py` to assert partial content includes real ops-derived sections. Use monkeypatch where necessary so the UI route does not depend on fragile live DB data.

Example:

```python
async def test_ui_ops_health_partial_renders_heading(client: AsyncClient) -> None:
    response = await client.get("/ui/partials/ops/health")
    assert "System Health" in response.text


async def test_ui_ops_queue_overview_partial_renders_table(client: AsyncClient) -> None:
    response = await client.get("/ui/partials/ops/queue-overview")
    assert "Queue Overview" in response.text
    assert "Field" in response.text
```

- [ ] **Step 2: Run tests to verify RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py -q
```

Expected: FAIL because partials still return placeholders without structured blocks.

- [ ] **Step 3: Connect router to real ops services and render compact enterprise blocks**

Update `src/web/ui_router.py` to depend on a DB session and use existing ops service functions and/or schema-compatible data assembly from the backend.

Implementation constraints:

- use real ops data already available in the backend
- do not invent fake metrics
- if `/ops/dashboard` service exists, use it for the top-level metrics foundation
- if queue/cost data are exposed through separate ops services, compose them server-side within the UI router

Render the partials with compact Tailwind layouts:

- `health.html`
  - compact health/status cards or badge row
- `top_metrics.html`
  - 4-6 compact metric cards
- `queue_overview.html`
  - dense table with field counts
- `cost_summary.html`
  - summary cards plus optional small breakdown list

- [ ] **Step 4: Run tests to verify GREEN**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py tests/test_ops_api.py -q
```

Expected: UI route tests pass without regressing ops API tests.

## Task 5: Final verification for Phase 1 UI

**Files:**
- Verify all UI files from Tasks 1-4

- [ ] **Step 1: Run focused UI test suite**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py -q
```

Expected: PASS

- [ ] **Step 2: Run lint on touched files**

Run:

```bash
.venv/bin/ruff check src/main.py src/web/ui_router.py tests/test_ui_ops_dashboard.py
```

Expected: `All checks passed!`

- [ ] **Step 3: Run runtime smoke**

Run:

```bash
docker compose up -d --build --force-recreate app
curl -s http://localhost:8000/ui/ops | head -n 40
curl -s http://localhost:8000/ui/partials/ops/health | head -n 40
```

Expected:

- page HTML returns successfully
- partial HTML returns successfully
- no app boot regression
