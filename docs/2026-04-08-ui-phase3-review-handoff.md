# UI Phase 3 Review Handoff

Date: 2026-04-08

## Review Scope

This handoff is for **UI Phase 3 only**: the Field Setup Workspace.

Please review only the active files listed below.

## Phase 3 Goal

Build the manager-facing Field Setup Workspace at `/ui/fields/{id}/setup` using:

- FastAPI
- Jinja2
- TailwindCSS via CDN
- HTMX

Required behaviors implemented in this phase:

- render a field-specific setup workspace
- show the **Readiness Panel** prominently at the top
- show current field sources in a data-dense management table
- show current schedule slots in a data-dense management table
- add sources via **inline HTMX form**
- add schedule slots via **inline HTMX form**
- refresh the Readiness Panel after successful mutations using `hx-swap-oob`
- allow activate/pause actions directly from the readiness panel

## Active Files To Review

Backend/UI wiring:

- `src/web/ui_router.py`
- `src/main.py`

Templates:

- `src/web/templates/base.html`
- `src/web/templates/fields/setup.html`
- `src/web/templates/partials/fields/readiness_panel.html`
- `src/web/templates/partials/fields/sources_table.html`
- `src/web/templates/partials/fields/source_row.html`
- `src/web/templates/partials/fields/source_form.html`
- `src/web/templates/partials/fields/source_form_empty.html`
- `src/web/templates/partials/fields/slots_table.html`
- `src/web/templates/partials/fields/slot_row.html`
- `src/web/templates/partials/fields/slot_form.html`
- `src/web/templates/partials/fields/slot_form_empty.html`

Tests:

- `tests/test_ui_field_setup_workspace.py`

## Important Review Notes

- this phase follows the same UI constitution as earlier phases: Jinja2 + Tailwind + HTMX only
- there is no React/Vue/custom CSS/custom frontend JS
- stale prototype/root HTML files are not part of the active tree
- review only the active files above
- UI routes reuse backend/domain services directly instead of making internal HTTP calls for reads
- create flows use UI-side wrapper routes because the existing field APIs are JSON-oriented while HTMX needs HTML partial responses

## Workspace Structure

The page at `/ui/fields/{id}/setup` is organized into three primary regions:

1. **Readiness Panel**
   - current field identity and state
   - blockers and warnings
   - policy snapshot
   - activate/pause actions

2. **Sources Section**
   - source table
   - `+ Thêm Nguồn` button
   - inline source form region directly below the table

3. **Schedule Slots Section**
   - slot table
   - `+ Thêm Mốc lịch` button
   - inline slot form region directly below the table

## HTMX Interaction Model

### Source Form

The `+ Thêm Nguồn` button loads an inline form using:

- `hx-get="/ui/partials/fields/{field_id}/source-form"`
- target: `#field-source-form-region`
- swap: `outerHTML`

Submit uses:

- `hx-post="/ui/partials/fields/{field_id}/sources"`
- target: `#field-source-form-region`
- swap: `outerHTML`

On success, the response returns:

- an empty form region reset
- an out-of-band refresh for `#field-sources-section`
- an out-of-band refresh for `#field-readiness-panel`

### Slot Form

The `+ Thêm Mốc lịch` button loads an inline form using:

- `hx-get="/ui/partials/fields/{field_id}/slot-form"`
- target: `#field-slot-form-region`
- swap: `outerHTML`

Submit uses:

- `hx-post="/ui/partials/fields/{field_id}/slots"`
- target: `#field-slot-form-region`
- swap: `outerHTML`

On success, the response returns:

- an empty form region reset
- an out-of-band refresh for `#field-slots-section`
- an out-of-band refresh for `#field-readiness-panel`

### Activate / Pause

The readiness panel includes direct HTMX actions:

- `hx-post="/ui/partials/fields/{field_id}/activate"`
- `hx-post="/ui/partials/fields/{field_id}/pause"`
- target: `#field-readiness-panel`
- swap: `outerHTML`

## Technical Notes

### 1. Form submission compatibility

The current environment still does not rely on `python-multipart`.

To keep this phase dependency-light and consistent with prior HTMX work, the UI wrapper routes parse `application/x-www-form-urlencoded` request bodies directly.

This affects:

- `POST /ui/partials/fields/{field_id}/sources`
- `POST /ui/partials/fields/{field_id}/slots`

### 2. Validation behavior

Two edge cases were explicitly hardened during implementation:

- malformed numeric input (for example `priority=abc`) now re-renders the inline form with validation feedback instead of causing a server error
- stale/missing `field_id` preserves `404` instead of being swallowed into an inline form error response

### 3. Read-only data reuse

The page load and readiness refresh paths reuse existing field setup domain logic from the backend instead of issuing internal HTTP calls.

## Verification Evidence

Focused Phase 3 UI tests:

```bash
.venv/bin/python -m pytest tests/test_ui_field_setup_workspace.py -q
```

Result:

- `8 passed, 1 warning`

Lint:

```bash
.venv/bin/ruff check src/web/ui_router.py tests/test_ui_field_setup_workspace.py
```

Result:

- `All checks passed!`

Full regression:

```bash
.venv/bin/python -m pytest -q
```

Result:

- `212 passed, 1 warning`

## Review Questions

Please review for:

- compliance with `docs/UI_design_guideline.md`
- whether the readiness panel is prominent and appropriately data-dense
- whether inline forms are the correct interaction model for this control-plane workspace
- correctness of the HTMX `hx-swap-oob` strategy for readiness refresh
- whether direct backend/domain reuse remains appropriate in this monolith UI layer
- whether the form-urlencoded parsing approach is acceptable for this phase

## Repo Hygiene Status

Phase-end cleanup has already been performed:

- repo-local `__pycache__` directories were removed
- the active `src/web` tree was rechecked to ensure only current templates/routes remain in scope

## Current Status

Status: Ready for architecture review
