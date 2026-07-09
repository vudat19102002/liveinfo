# UI Field Create Flow Review Handoff

Date: 2026-04-11

## Review Scope

This handoff is for **UI Field Create Flow only**.

Please review only the active files listed below.

## Feature Goal

Add a manager-facing web flow for creating a new Field from the UI and redirecting the operator directly into the new Field Setup workspace.

Implemented flow:

1. operator opens `/ui/fields/new`
2. operator fills `Tên Lĩnh vực` and optional `Mô tả chi tiết`
3. form submits via HTMX using `hx-post` and `hx-swap="none"`
4. backend validates input
5. backend creates a new `Package`
6. backend returns `303` plus `HX-Redirect`
7. browser lands on `/ui/fields/{id}/setup`

## Active Files To Review

Backend/UI wiring:

- `src/web/ui_router.py`
- `src/main.py`

Templates:

- `src/web/templates/fields/new.html`
- `src/web/templates/ops/dashboard.html`
- `src/web/templates/base.html`

Tests:

- `tests/test_ui_field_setup_workspace.py`
- `tests/test_ui_ops_dashboard.py`

Docs:

- `docs/superpowers/specs/2026-04-11-ui-field-create-flow-design.md`
- `docs/superpowers/plans/2026-04-11-ui-field-create-flow-implementation.md`

## Important Review Notes

- this feature follows the same UI constitution as earlier work: FastAPI + Jinja2 + Tailwind + HTMX only
- there is no custom JavaScript
- the create flow uses a UI wrapper route in `src/web/ui_router.py`, not an internal HTTP call
- redirect behavior is intentionally dual-mode for HTMX compatibility:
  - HTTP `303 Location`
  - `HX-Redirect` header

## Route Behavior

### `GET /ui/fields/new`

Renders `fields/new.html` with:

- `page_title`
- `nav_items` with active key `ops`
- `values={}`
- `errors=[]`

### `POST /ui/fields/new`

Behavior:

- parses form body using `_form_values`
- reads `name` and `description`
- trims both values before persistence
- if `name` is empty, re-renders the same form with:
  - `Tên lĩnh vực không được để trống`
- if valid, creates:
  - `Package(name, description, is_active=False, is_paused=False)`
- returns:
  - `RedirectResponse(url=f"/ui/fields/{id}/setup", status_code=303)`
  - `HX-Redirect: /ui/fields/{id}/setup`

## Template Behavior

### `src/web/templates/fields/new.html`

The form:

- extends `base.html`
- is Vietnamese-first
- uses Tailwind styling consistent with the existing B2B control-plane UI
- includes:
  - `Tên Lĩnh vực` input
  - `Mô tả chi tiết` textarea
  - submit button `Lưu / Tạo mới`
  - cancel link `Hủy` back to `/ui/ops`
- uses:
  - `hx-post="/ui/fields/new"`
  - `hx-swap="none"`

### `src/web/templates/ops/dashboard.html`

The dashboard header now includes a prominent CTA:

- `+ Tạo Lĩnh vực mới`
- link target: `/ui/fields/new`

## Verification Evidence

Focused tests:

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py tests/test_ui_ops_dashboard.py -q
```

Result:

- `14 passed, 1 warning`

Lint:

```bash
.venv/bin/ruff check src/web/ui_router.py tests/test_ui_field_setup_workspace.py tests/test_ui_ops_dashboard.py
```

Result:

- `All checks passed!`

Full regression:

```bash
.venv/bin/python -m pytest -q
```

Result:

- `227 passed, 1 warning`

## Review Questions

Please review for:

- compliance with `docs/UI_design_guideline.md`
- whether the create flow fits the existing control-plane UX
- whether the `303 + HX-Redirect` pattern is the correct HTMX behavior here
- whether the dashboard CTA is placed appropriately and is prominent enough
- whether the validation behavior is sufficient for this phase

## Repo Hygiene Status

Phase-end cleanup has already been performed:

- repo-local `__pycache__` directories were removed
- focused tests were rerun after cleanup

## Current Status

Status: Ready for architecture review
