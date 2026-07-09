# UI Field Directory Navigation Implementation Plan

Date: 2026-04-12
Spec: `docs/superpowers/specs/2026-04-12-ui-field-directory-navigation-design.md`

## Objective

Close the current Field navigation gap by introducing a Field Directory hub at `/ui/fields` and rewiring the UI so users can move between Create → Setup → Policy → Publish without manually editing `field_id` in the browser.

## Scope

In scope:

- add `GET /ui/fields`
- render a manager-facing Field Directory page
- list all Fields with useful status/context
- add direct per-field links to Setup and Policy
- add Publish navigation affordance from the directory
- update sidebar semantics so Field-related items lead to the directory when no field context is active
- add explicit backlink from Setup and Policy pages to the directory
- add/update tests for the new navigation model

Out of scope:

- search/filter/sort/pagination for Fields
- field editing from the directory
- field deletion/archive actions
- a field-specific publish page
- auth or permissions

## Implementation Steps

### 1. Add failing tests first

Update/add UI tests to lock the expected navigation behavior before implementation:

- new `/ui/fields` page renders successfully
- seeded Fields appear in the directory
- directory contains links to:
  - `/ui/fields/{id}/setup`
  - `/ui/fields/{id}/policy`
  - `/ui/fields/new`
- sidebar links for `Cấu hình Nguồn & Lịch` and `Cấu hình AI (Policy)` point to `/ui/fields` in non-field-specific contexts
- Setup page contains backlink to `/ui/fields`
- Policy page contains backlink to `/ui/fields`

Primary test files likely affected:

- `tests/test_ui_field_setup_workspace.py`
- `tests/test_ui_policy_workspace.py`
- add `tests/test_ui_field_directory.py`
- potentially `tests/test_ui_ops_dashboard.py`

### 2. Add Field Directory data loader in UI router

In `src/web/ui_router.py`:

- add a helper that loads all `Package` rows ordered predictably
- enrich each Field with:
  - basic identity and status
  - source count
  - slot count
  - lightweight readiness summary

Prefer direct service/domain reuse and lightweight SQL queries over internal HTTP calls.

### 3. Add `/ui/fields` route

In `src/web/ui_router.py`:

- add `GET /ui/fields`
- render a new `fields/index.html` template
- pass:
  - `page_title`
  - `nav_items`
  - Field directory data
  - top-line summary counts

### 4. Create Field Directory template(s)

Add:

- `src/web/templates/fields/index.html`
- optionally `src/web/templates/partials/fields/directory_table.html`

The page should include:

- workspace header
- CTA `+ Tạo Lĩnh vực mới`
- top-line summary cards
- a data-dense Field table/card list
- action links per row:
  - `Thiết lập`
  - `Policy`
  - `Xuất bản`

### 5. Rewire navigation links

Update `src/web/ui_router.py` navigation behavior so that when no concrete field context is present:

- `Cấu hình Nguồn & Lịch` → `/ui/fields`
- `Cấu hình AI (Policy)` → `/ui/fields`
- `Xuất bản` remains `/ui/publishes`

Keep field-specific highlighting behavior intact where appropriate.

### 6. Add backlinks in field-specific pages

Update:

- `src/web/templates/fields/setup.html`
- `src/web/templates/policy/workspace.html`

Add a visible backlink near the header:

- `← Quay lại Danh mục Field`

This should be plain server-rendered navigation, not HTMX.

### 7. Light Ops integration

Update `src/web/templates/ops/dashboard.html` so the dashboard provides a clear route into the Field Directory.

This can be either:

- an additional secondary CTA to `/ui/fields`, or
- an adjustment of existing field-related CTA placement if it improves clarity

The goal is discoverability, not redesign.

### 8. Verification

Run at minimum:

- focused UI test slice for directory/setup/policy/ops
- `ruff` on changed Python test files
- full `pytest -q`

### 9. Repo hygiene cleanup

At phase end:

- remove repo-local `__pycache__`
- re-run the focused navigation/UI test slice
- confirm no stale HTML/prototype files were introduced

## Expected Files

Likely new/updated files:

- `src/web/ui_router.py`
- `src/web/templates/base.html`
- `src/web/templates/ops/dashboard.html`
- `src/web/templates/fields/index.html`
- `src/web/templates/fields/setup.html`
- `src/web/templates/policy/workspace.html`
- possibly `src/web/templates/partials/fields/directory_table.html`
- `tests/test_ui_field_directory.py`
- `tests/test_ui_field_setup_workspace.py`
- `tests/test_ui_policy_workspace.py`
- possibly `tests/test_ui_ops_dashboard.py`

## Risks / Watchouts

- do not break current field-context nav highlighting for Setup/Policy pages
- keep Field Directory simple; do not drift into search/filter feature work
- do not introduce internal HTTP calls from UI router
- keep the Publish link semantics honest: it is a navigation affordance to the existing publish workspace, not a fake field-scoped publish execution

## Definition of Done

This batch is done when:

- `/ui/fields` exists and is usable as the main Field hub
- users can reach Setup and Policy for any Field without hand-editing URLs
- field-specific pages provide a clear way back to the directory
- tests covering the new navigation flow pass
- full regression remains green
- repo hygiene cleanup is completed
