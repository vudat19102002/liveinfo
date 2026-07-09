# UI Phase 3 Field Setup Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (recommended) or `executing-plans` to implement this plan task-by-task. Each task below assumes test-first implementation and must end with repo hygiene cleanup plus verification.

**Goal:** Build the Field Setup Workspace at `/ui/fields/{field_id}/setup` with a live readiness panel, inline source management, inline schedule slot management, and HTMX/OOB updates that keep the operator on one dense control-plane screen.

**Architecture:** Extend `src/web/ui_router.py` with a field setup page plus HTMX partial routes and UI wrapper mutation endpoints. Reuse `base.html`, render a full page with three regions (readiness, sources, slots), and use `hx-swap-oob` to refresh the readiness panel after create/update/delete/activate/pause actions. Reuse existing field-domain services for reads and mutations rather than making internal HTTP calls.

**Tech Stack:** FastAPI, Jinja2, TailwindCSS via CDN, HTMX, pytest

---

## File Map

### New files to create

- `src/web/templates/fields/setup.html`
  - full Field Setup workspace page
- `src/web/templates/partials/fields/readiness_panel.html`
  - readiness panel fragment
- `src/web/templates/partials/fields/sources_table.html`
  - sources section/table fragment
- `src/web/templates/partials/fields/source_row.html`
  - single source row fragment
- `src/web/templates/partials/fields/source_form.html`
  - inline source add form fragment
- `src/web/templates/partials/fields/source_form_empty.html`
  - empty/reset source form region
- `src/web/templates/partials/fields/slots_table.html`
  - slots section/table fragment
- `src/web/templates/partials/fields/slot_row.html`
  - single slot row fragment
- `src/web/templates/partials/fields/slot_form.html`
  - inline slot add form fragment
- `src/web/templates/partials/fields/slot_form_empty.html`
  - empty/reset slot form region
- `tests/test_ui_field_setup_workspace.py`
  - route-level UI tests for Phase 3

### Existing files to modify

- `src/web/ui_router.py`
  - add page route, partial routes, and wrapper mutation routes
- `src/web/templates/base.html`
  - ensure `Field Setup` nav state can be active
- `src/main.py`
  - expected to stay unchanged unless route wiring needs adjustment

---

## Task 1: Add failing UI tests for the Field Setup workspace

**Files:**
- Create: `tests/test_ui_field_setup_workspace.py`

- [ ] **Step 1: Write RED tests for `/ui/fields/{id}/setup` and key fragments**

Add tests covering at minimum:

- `/ui/fields/{id}/setup` returns `200` and HTML
- page contains:
  - `Field Setup`
  - readiness panel block
  - sources section
  - schedule slots section
- readiness panel shows seeded blockers/warnings/ready state correctly
- `GET /ui/partials/fields/{id}/source-form` returns inline source form
- `GET /ui/partials/fields/{id}/slot-form` returns inline slot form
- source create wrapper returns HTML containing:
  - updated source section
  - readiness panel with `hx-swap-oob`
- slot create wrapper returns HTML containing:
  - updated slot section
  - readiness panel with `hx-swap-oob`
- activate/pause wrapper routes update readiness/status region correctly

Use temporary DB data based on existing field setup/source/slot API test helpers.

- [ ] **Step 2: Run tests to confirm RED**

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

Expected: FAIL because the UI workspace routes and templates do not exist yet.

---

## Task 2: Implement page route and field workspace data loaders

**Files:**
- Modify: `src/web/ui_router.py`

- [ ] **Step 1: Add field setup loaders**

Add helpers that load real backend data for:

- field setup workspace payload
- readiness panel data
- sources list
- slots list
- current field metadata/status

Prefer reuse of existing field-domain service functions such as `get_field_setup(...)`, `activate_field(...)`, `pause_field(...)`, and CRUD service functions for sources/slots.

- [ ] **Step 2: Add page and fragment routes**

Add routes for:

- `GET /ui/fields/{field_id}/setup`
- `GET /ui/partials/fields/{field_id}/readiness-panel`
- `GET /ui/partials/fields/{field_id}/sources-table`
- `GET /ui/partials/fields/{field_id}/source-form`
- `GET /ui/partials/fields/{field_id}/source-form/empty`
- `GET /ui/partials/fields/{field_id}/slots-table`
- `GET /ui/partials/fields/{field_id}/slot-form`
- `GET /ui/partials/fields/{field_id}/slot-form/empty`

Each fragment route should return only the HTML needed for HTMX updates.

- [ ] **Step 3: Re-run tests incrementally**

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

---

## Task 3: Build the page shell and readiness panel

**Files:**
- Create: `src/web/templates/fields/setup.html`
- Create: `src/web/templates/partials/fields/readiness_panel.html`
- Modify: `src/web/templates/base.html` (only if nav handling needs it)

- [ ] **Step 1: Build the page shell**

The page should:

- extend `base.html`
- mark `Field Setup` active in nav
- render a strong page header with field name/context
- render three vertical regions in order:
  1. readiness panel
  2. sources section
  3. slots section

- [ ] **Step 2: Build readiness panel fragment**

The readiness panel should show:

- current field status
- ready/not-ready state
- blockers
- warnings
- suggestions (if present)
- activate and pause actions

Use semantic badge colors from the UI constitution.

- [ ] **Step 3: Re-run focused tests**

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

---

## Task 4: Implement Sources section with inline add form and OOB readiness refresh

**Files:**
- Create: `src/web/templates/partials/fields/sources_table.html`
- Create: `src/web/templates/partials/fields/source_row.html`
- Create: `src/web/templates/partials/fields/source_form.html`
- Create: `src/web/templates/partials/fields/source_form_empty.html`
- Modify: `src/web/ui_router.py`

- [ ] **Step 1: Build sources table fragment**

Render a compact operational table with:

- source name
- platform
- kind
- collection method
- entry value
- priority
- enabled
- trust tier
- experimental state

Include a `+ Thêm Nguồn` action that loads the inline add form.

- [ ] **Step 2: Build inline add form fragment**

The source form should render inline below the table and support the minimum fields needed by backend create validation.

- [ ] **Step 3: Add UI wrapper create route**

Add a UI-side mutation route such as:

- `POST /ui/fields/{field_id}/sources/create`

This wrapper should:

- parse incoming HTMX form data
- call existing field source create service logic
- return HTML that updates:
  - the sources section
  - the source form region (reset/empty)
  - the readiness panel via `hx-swap-oob`

- [ ] **Step 4: Re-run focused tests**

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

---

## Task 5: Implement Schedule Slots section with inline add form and OOB readiness refresh

**Files:**
- Create: `src/web/templates/partials/fields/slots_table.html`
- Create: `src/web/templates/partials/fields/slot_row.html`
- Create: `src/web/templates/partials/fields/slot_form.html`
- Create: `src/web/templates/partials/fields/slot_form_empty.html`
- Modify: `src/web/ui_router.py`

- [ ] **Step 1: Build slots table fragment**

Render a compact schedule table with:

- slot name
- active state
- deadline time
- timezone
- delivery target
- collection window hours
- cutoff minutes before deadline
- dedup lookback hours

Include a `+ Thêm Mốc lịch` action that loads the inline add form.

- [ ] **Step 2: Build inline slot form fragment**

The slot form should render inline below the table and support the minimum fields needed by backend create validation.

- [ ] **Step 3: Add UI wrapper create route**

Add a UI-side mutation route such as:

- `POST /ui/fields/{field_id}/slots/create`

This wrapper should:

- parse incoming HTMX form data
- call existing schedule slot create service logic
- return HTML that updates:
  - the slots section
  - the slot form region (reset/empty)
  - the readiness panel via `hx-swap-oob`

- [ ] **Step 4: Re-run focused tests**

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

---

## Task 6: Implement activate/pause HTMX actions in readiness panel

**Files:**
- Modify: `src/web/templates/partials/fields/readiness_panel.html`
- Modify: `src/web/ui_router.py`

- [ ] **Step 1: Add UI wrapper routes for activate/pause**

Add HTMX-friendly wrapper routes such as:

- `POST /ui/fields/{field_id}/activate`
- `POST /ui/fields/{field_id}/pause`

These wrappers should reuse existing field-domain activation/pause logic.

- [ ] **Step 2: Render actions in readiness panel**

Buttons should:

- update the readiness panel in place
- preserve blockers on failed activation
- reflect current field status cleanly after success

- [ ] **Step 3: Re-run focused tests**

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

---

## Task 7: Verify, clean repo artifacts, and regression-check Phase 3

**Files:**
- all touched files above

- [ ] **Step 1: Focused verification**

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

- [ ] **Step 2: Lint touched files**

```bash
.venv/bin/ruff check src/web/ui_router.py tests/test_ui_field_setup_workspace.py
```

- [ ] **Step 3: Full regression**

```bash
.venv/bin/python -m pytest -q
```

- [ ] **Step 4: Repo hygiene cleanup (mandatory)**

Before calling the phase complete:

- remove stale prototype or duplicate template files
- remove repo-local cache/artifact noise if safely removable
- confirm `src/web` contains only active Phase 1/2/3 UI files

- [ ] **Step 5: Post-clean verification**

Re-run at least:

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

If cleanup touched shared files, rerun full regression again.

---

## Expected End State

After Phase 3:

- `/ui/fields/{field_id}/setup` renders a real field setup workspace
- readiness is visible and updates in real time
- sources can be added inline
- schedule slots can be added inline
- activate/pause is available from the readiness panel
- focused UI tests pass
- repo remains clean with no stale UI artifacts left behind
