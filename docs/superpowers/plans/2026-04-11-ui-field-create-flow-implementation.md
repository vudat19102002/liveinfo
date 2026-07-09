# UI Field Create Flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a web UI flow to create a new Field and redirect directly into its setup workspace.

**Architecture:** Extend `src/web/ui_router.py` with a GET/POST UI wrapper pair, render a new Jinja2 form template, and add a dashboard CTA. Use HTMX form submission with redirect headers instead of custom JavaScript.

**Tech Stack:** FastAPI, Jinja2, TailwindCSS, HTMX, SQLAlchemy async, pytest.

---

## File Map

**Modify:**
- `src/web/ui_router.py`
- `src/web/templates/ops/dashboard.html`
- `tests/test_ui_field_setup_workspace.py`

**Create:**
- `src/web/templates/fields/new.html`

### Task 1: Add failing tests for new Field UI flow

**Files:**
- Modify: `tests/test_ui_field_setup_workspace.py`

- [ ] Add tests for:
  - `GET /ui/fields/new` renders form shell
  - `POST /ui/fields/new` with empty name re-renders form + error
  - `POST /ui/fields/new` with valid form creates `Package` and returns `303` + `HX-Redirect`
  - ops dashboard contains CTA linking to `/ui/fields/new`

- [ ] Run:

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

Expected: FAIL on missing route/template behavior.

### Task 2: Implement UI routes and template

**Files:**
- Modify: `src/web/ui_router.py`
- Create: `src/web/templates/fields/new.html`

- [ ] Add `GET /ui/fields/new`
- [ ] Add `POST /ui/fields/new`
- [ ] Parse form with `_form_values`
- [ ] Validate trimmed `name`
- [ ] Create `Package`
- [ ] Return `RedirectResponse(..., status_code=303)` + `HX-Redirect`
- [ ] Render Vietnamese form template with Tailwind and HTMX

- [ ] Run:

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

Expected: PASS

### Task 3: Add dashboard CTA

**Files:**
- Modify: `src/web/templates/ops/dashboard.html`
- Modify: `tests/test_ui_ops_dashboard.py`

- [ ] Add prominent `+ Tạo Lĩnh vực mới` CTA linking to `/ui/fields/new`
- [ ] Update ops dashboard test to assert the CTA exists

- [ ] Run:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py tests/test_ui_field_setup_workspace.py -q
```

Expected: PASS

### Task 4: Full verification and cleanup

**Files:**
- Verify: `src/web/ui_router.py`
- Verify: `src/web/templates/fields/new.html`
- Verify: `src/web/templates/ops/dashboard.html`
- Verify: `tests/test_ui_field_setup_workspace.py`
- Verify: `tests/test_ui_ops_dashboard.py`

- [ ] Run focused slice:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py tests/test_ui_field_setup_workspace.py -q
```

- [ ] Run full suite:

```bash
.venv/bin/python -m pytest -q
```

- [ ] Repo hygiene cleanup:

```bash
find src tests -type d -name '__pycache__' -prune -exec rm -rf {} +
```

- [ ] Post-clean verification:

```bash
.venv/bin/python -m pytest tests/test_ui_ops_dashboard.py tests/test_ui_field_setup_workspace.py -q
```
