# UI Phase 4 Policy Engine Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `/ui/fields/{id}/policy` as a Jinja2 + Tailwind + HTMX workspace for managing content filters, priority rules, and editorial rules with inline create/edit/delete flows and policy snapshot OOB refresh.

**Architecture:** Reuse the existing policy backend/domain services directly from `src/policies/service.py`, and add UI-specific HTML wrapper routes in `src/web/ui_router.py` for HTMX interactions. Follow the same componentized partial + inline form + `hx-swap-oob` pattern established in Phase 3 so each rule section is independently replaceable while the shared snapshot panel stays in sync.

**Tech Stack:** FastAPI, Jinja2, TailwindCSS via CDN, HTMX, pytest, ruff.

---

## File Map

### Existing files to modify

- `src/web/ui_router.py`
  - add the full page route for `/ui/fields/{id}/policy`
  - add read-only fragment routes for rule rows/cards and edit forms
  - add UI wrapper create/update/delete routes for all three rule groups
  - add helpers to load workspace data, parse form-urlencoded HTMX payloads, and build Pydantic payloads for policy rules
- `src/web/templates/base.html`
  - update the `Policy Engine` nav item to link to the active workspace when `field_id` is available

### New templates to create

- `src/web/templates/policy/workspace.html`
- `src/web/templates/partials/policy/snapshot.html`
- `src/web/templates/partials/policy/content_filters_section.html`
- `src/web/templates/partials/policy/content_filter_row.html`
- `src/web/templates/partials/policy/content_filter_form.html`
- `src/web/templates/partials/policy/content_filter_form_empty.html`
- `src/web/templates/partials/policy/priority_rules_section.html`
- `src/web/templates/partials/policy/priority_rule_row.html`
- `src/web/templates/partials/policy/priority_rule_form.html`
- `src/web/templates/partials/policy/priority_rule_form_empty.html`
- `src/web/templates/partials/policy/editorial_rules_section.html`
- `src/web/templates/partials/policy/editorial_rule_row.html`
- `src/web/templates/partials/policy/editorial_rule_form.html`
- `src/web/templates/partials/policy/editorial_rule_form_empty.html`

### New tests to create

- `tests/test_ui_policy_workspace.py`
  - focused UI tests for page shell, create/edit form rendering, mutation HTML responses, OOB snapshot refresh, validation handling, and stale resource behavior

### Reference files to inspect during implementation

- `src/web/templates/fields/setup.html`
- `src/web/templates/partials/fields/readiness_panel.html`
- `src/web/templates/partials/fields/source_form.html`
- `src/web/templates/partials/reviews/article_card.html`
- `src/web/ui_router.py`
- `src/policies/service.py`
- `src/policies/schemas.py`
- `src/fields/router.py`
- `tests/test_ui_field_setup_workspace.py`
- `tests/test_policy_api.py`

---

### Task 1: Write the RED tests for the Policy workspace shell and create-form partials

**Files:**
- Create: `tests/test_ui_policy_workspace.py`
- Reference: `tests/test_ui_reviews_queue.py`
- Reference: `tests/test_ui_field_setup_workspace.py`

- [ ] **Step 1: Write the failing test for the full page shell**

Add a test that seeds one field with at least one content filter, one priority rule, and one editorial rule, then asserts:
- `GET /ui/fields/{field_id}/policy` returns `200`
- response content type is HTML
- body contains:
  - `Policy Engine Workspace`
  - the seeded field name
  - `Policy Snapshot`
  - `Content Filters`
  - `Priority Rules`
  - `Editorial Rules`
  - `+ Thêm Rule`

- [ ] **Step 2: Run the single shell test to confirm RED**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py::test_ui_policy_workspace_page_renders_shell -q
```

Expected:
- FAIL with `404` or missing HTML markers because the route/templates do not exist yet.

- [ ] **Step 3: Write failing tests for create-form partials**

Add tests that assert:
- `GET /ui/partials/fields/{field_id}/policy/content-filters/new` returns HTML containing:
  - form region id
  - `name`, `severity`, `instruction`, `examples_positive`, `examples_negative`
  - `hx-post="/ui/partials/fields/{field_id}/policy/content-filters"`
- `GET /ui/partials/fields/{field_id}/policy/priority-rules/new` returns HTML containing:
  - `name`, `order`, `instruction`
  - `hx-post="/ui/partials/fields/{field_id}/policy/priority-rules"`
- `GET /ui/partials/fields/{field_id}/policy/editorial-rules/new` returns HTML containing:
  - `name`, `order`, `instruction`
  - `hx-post="/ui/partials/fields/{field_id}/policy/editorial-rules"`

- [ ] **Step 4: Run the create-form partial tests to confirm RED**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected:
- FAIL with `404` or missing fragment markers.

---

### Task 2: Implement the Policy workspace page and static partial structure

**Files:**
- Modify: `src/web/ui_router.py`
- Create: `src/web/templates/policy/workspace.html`
- Create: `src/web/templates/partials/policy/snapshot.html`
- Create: `src/web/templates/partials/policy/content_filters_section.html`
- Create: `src/web/templates/partials/policy/priority_rules_section.html`
- Create: `src/web/templates/partials/policy/editorial_rules_section.html`
- Modify: `src/web/templates/base.html`
- Test: `tests/test_ui_policy_workspace.py`

- [ ] **Step 1: Add a workspace loader helper in `src/web/ui_router.py`**

Create a helper that calls `policy_service.get_policy_workspace(session, field_id=field_id)` and returns a context dict containing:
- `workspace`
- `field_id`
- `field_name`
- `summary`
- `field_settings`
- `content_filters`
- `priority_rules`
- `editorial_rules`

- [ ] **Step 2: Add `/ui/fields/{field_id}/policy` page route**

Render `policy/workspace.html` with:
- `page_title="Policy Engine Workspace"`
- `nav_items=_nav_items("policy", field_id=field_id)`
- workspace context from the helper above

- [ ] **Step 3: Update `src/web/templates/base.html` navigation**

Extend the existing `_nav_items(...)` behavior so the `Policy Engine` menu item resolves to `/ui/fields/{field_id}/policy` when `field_id` is present.

- [ ] **Step 4: Build the page shell template**

In `src/web/templates/policy/workspace.html`, extend `base.html` and render:
- workspace header
- include `partials/policy/snapshot.html`
- include all three section templates in stacked layout

- [ ] **Step 5: Build the first-pass snapshot and section shells**

Render the seeded rules in read-only rows/cards with:
- `Sửa`
- `Xóa`
- `+ Thêm Rule`
- dedicated empty form region under each section

- [ ] **Step 6: Run the page and partial tests to verify GREEN for the shell**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected:
- the shell and create-form route tests now pass or move on to the next missing behavior.

---

### Task 3: Implement create-inline flows with OOB snapshot refresh

**Files:**
- Modify: `src/web/ui_router.py`
- Create: `src/web/templates/partials/policy/content_filter_form.html`
- Create: `src/web/templates/partials/policy/content_filter_form_empty.html`
- Create: `src/web/templates/partials/policy/priority_rule_form.html`
- Create: `src/web/templates/partials/policy/priority_rule_form_empty.html`
- Create: `src/web/templates/partials/policy/editorial_rule_form.html`
- Create: `src/web/templates/partials/policy/editorial_rule_form_empty.html`
- Create/Modify: `src/web/templates/partials/policy/*_section.html`
- Test: `tests/test_ui_policy_workspace.py`

- [ ] **Step 1: Write failing tests for create mutation wrappers**

Add tests that submit form-urlencoded HTMX payloads to each create UI wrapper route and assert:
- status `200`
- the new rule name appears in the HTML
- response contains `hx-swap-oob`
- response contains snapshot panel target id
- response contains section OOB target id for the corresponding rule group

- [ ] **Step 2: Run the create mutation tests to confirm RED**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected:
- FAIL because create UI wrapper routes do not exist yet.

- [ ] **Step 3: Add form-urlencoded parsing helpers in `src/web/ui_router.py`**

Add small helpers to parse HTMX form bodies into:
- `ContentFilterRuleCreate`
- `SimpleRuleCreate` for priority rules
- `SimpleRuleCreate` for editorial rules

Handle `examples_positive` and `examples_negative` as newline-separated textarea input converted into string lists.

- [ ] **Step 4: Add create form partial routes**

Implement:
- `GET /ui/partials/fields/{field_id}/policy/content-filters/new`
- `GET /ui/partials/fields/{field_id}/policy/priority-rules/new`
- `GET /ui/partials/fields/{field_id}/policy/editorial-rules/new`

Each should render an inline form partial with empty defaults and no errors.

- [ ] **Step 5: Add create mutation wrapper routes**

Implement:
- `POST /ui/partials/fields/{field_id}/policy/content-filters`
- `POST /ui/partials/fields/{field_id}/policy/priority-rules`
- `POST /ui/partials/fields/{field_id}/policy/editorial-rules`

Each should:
- parse form-urlencoded body
- call the existing policy service create method
- on success, return concatenated HTML for:
  - empty form region reset
  - section OOB refresh
  - snapshot OOB refresh
- on validation error, re-render the same inline form with preserved values and visible errors
- preserve `404` for missing field ids

- [ ] **Step 6: Run the create wrapper tests to verify GREEN**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected:
- create-route tests pass.

---

### Task 4: Implement edit-inline and cancel flows for all rule groups

**Files:**
- Modify: `src/web/ui_router.py`
- Create: `src/web/templates/partials/policy/content_filter_row.html`
- Create: `src/web/templates/partials/policy/priority_rule_row.html`
- Create: `src/web/templates/partials/policy/editorial_rule_row.html`
- Modify: the three form partials from Task 3 so they support both create and edit modes
- Test: `tests/test_ui_policy_workspace.py`

- [ ] **Step 1: Write failing tests for edit form rendering**

Add tests that assert `GET .../{rule_id}/edit` returns a prefilled form for each of the three rule groups and contains:
- rule values from seeded data
- correct `hx-patch` URL
- `Hủy` button wiring back to the read-only fragment route

- [ ] **Step 2: Run edit-form tests to confirm RED**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected:
- FAIL because edit routes do not exist yet.

- [ ] **Step 3: Add read-only fragment routes**

Implement:
- `GET /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}`
- `GET /ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}`
- `GET /ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}`

Each returns the read-only row/card partial for `Hủy` and post-save replacement.

- [ ] **Step 4: Add edit form routes**

Implement:
- `GET /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}/edit`
- `GET /ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}/edit`
- `GET /ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}/edit`

Each route returns the matching prefilled form partial targeted at the current row/card.

- [ ] **Step 5: Add update wrapper routes**

Implement:
- `PATCH /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}`
- `PATCH /ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}`
- `PATCH /ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}`

Each should:
- parse form-urlencoded body
- call the existing policy service update method
- return:
  - updated read-only row/card replacing the form
  - OOB refresh of the snapshot panel
- re-render the edit form with errors on validation failure
- preserve `404` for stale field/rule ids

- [ ] **Step 6: Run the edit tests to verify GREEN**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected:
- edit and cancel interaction tests pass.

---

### Task 5: Implement delete flows and harden validation edge cases

**Files:**
- Modify: `src/web/ui_router.py`
- Modify: rule row partials to add delete buttons
- Test: `tests/test_ui_policy_workspace.py`

- [ ] **Step 1: Write failing tests for delete wrappers and validation edge cases**

Add tests asserting:
- delete wrapper for each rule group returns `200` with snapshot OOB refresh
- malformed numeric input (for example `order=abc`) re-renders the inline form instead of causing `500`
- missing field or rule ids preserve `404`

- [ ] **Step 2: Run the delete/edge-case tests to confirm RED**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected:
- FAIL because delete wrapper routes and error handling are incomplete.

- [ ] **Step 3: Add delete wrapper routes**

Implement:
- `DELETE /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}`
- `DELETE /ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}`
- `DELETE /ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}`

Each should:
- call the existing delete service
- return an empty primary response body or deletion-friendly fragment behavior for the targeted row/card
- include OOB snapshot refresh HTML
- preserve `404` for stale ids

- [ ] **Step 4: Harden payload parsing and validation**

Make sure UI wrapper parsing does not raise raw `ValueError` for invalid numeric inputs. Let Pydantic own validation so the inline form can re-render with useful errors.

- [ ] **Step 5: Run focused tests to verify GREEN**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected:
- delete and validation tests pass.

---

### Task 6: Full verification and repo hygiene cleanup

**Files:**
- Verify: `src/web/ui_router.py`
- Verify: `src/web/templates/policy/*.html`
- Verify: `src/web/templates/partials/policy/*.html`
- Verify: `tests/test_ui_policy_workspace.py`

- [ ] **Step 1: Run focused lint and UI/policy regression slice**

Run:
```bash
.venv/bin/ruff check src/web/ui_router.py tests/test_ui_policy_workspace.py
.venv/bin/python -m pytest \
  tests/test_ui_policy_workspace.py \
  tests/test_ui_ops_dashboard.py \
  tests/test_ui_reviews_queue.py \
  tests/test_ui_field_setup_workspace.py \
  tests/test_policy_api.py -q
```

Expected:
- all checks pass.

- [ ] **Step 2: Run full regression**

Run:
```bash
.venv/bin/python -m pytest -q
```

Expected:
- full suite passes.

- [ ] **Step 3: Repo hygiene cleanup**

Run cleanup for repo-local generated clutter only:
```bash
find src tests -type d -name '__pycache__' -prune -exec rm -rf {} +
```

Then re-check the active web tree:
```bash
find src/web -maxdepth 3 -type f | sort
```

Expected:
- only active UI files remain in `src/web`
- no stray prototype HTML files are left behind.

- [ ] **Step 4: Post-clean verification**

Run:
```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Expected:
- Phase 4 focused tests still pass after cleanup.
