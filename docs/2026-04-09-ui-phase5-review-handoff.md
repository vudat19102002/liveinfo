# UI Phase 5 Review Handoff

Date: 2026-04-09

## Review Scope

This handoff is for **UI Phase 5 only**: the Publish Workspace.

Please review only the active files listed below.

## Phase 5 Goal

Build the manager-facing Publish Workspace at `/ui/publishes` using:

- FastAPI
- Jinja2
- TailwindCSS via CDN
- HTMX

Required behaviors implemented in this phase:

- render approved-but-unpublished articles only
- group articles by field because publish is a field-level backend operation
- show a field header with field name and approved article count
- show the approved article list for each field group
- expose a large `Xuất bản Field này` action per field group
- use `hx-post="/ui/partials/publishes/{field_id}/run"`
- use `hx-indicator` to show a loading state while XML generation is running
- remove the published field group from the screen by refreshing the grouped section after success
- show a no-pending empty state when no approved articles remain

## Active Files To Review

Backend/UI wiring:

- `src/web/ui_router.py`
- `src/main.py`

Templates:

- `src/web/templates/base.html`
- `src/web/templates/publishes/workspace.html`
- `src/web/templates/partials/publishes/groups_section.html`
- `src/web/templates/partials/publishes/field_group.html`
- `src/web/templates/partials/publishes/feedback.html`

Tests:

- `tests/test_ui_publishes_workspace.py`

## Important Review Notes

- this phase follows the same UI constitution as earlier phases: Jinja2 + Tailwind + HTMX only
- there is no React/Vue/custom CSS/custom frontend JS
- stale prototype/root HTML files are not part of the active tree
- review only the active files above
- UI routes reuse backend/domain services directly instead of making internal HTTP calls for reads or publish execution
- the UI-side publish wrapper returns HTML partials plus out-of-band feedback instead of introducing a second publish API contract

## Workspace Structure

The page at `/ui/publishes` is organized into two primary regions:

1. **Feedback Region**
   - top-of-page publish result feedback
   - updated using `hx-swap-oob` after a publish run

2. **Grouped Publish Queue**
   - groups approved articles by field
   - each field group includes:
     - field name
     - approved count badge
     - article list
     - large `Xuất bản Field này` action

## HTMX Interaction Model

### Publish Field Group

Each field group has a publish button using:

- `hx-post="/ui/partials/publishes/{field_id}/run"`
- `hx-target="#publishes-groups-region"`
- `hx-swap="outerHTML"`
- `hx-indicator="#publish-indicator-{field_id}"`

This keeps the interaction field-scoped while allowing the grouped queue to refresh in a single safe swap.

### Loading State

Each field group contains a field-local loading indicator bound to the publish button.

This ensures operators see a visible publish-in-progress state while XML files are being generated.

### Success Behavior

On success, the wrapper response returns:

- a refreshed `#publishes-groups-region`
- an out-of-band refresh for `#publishes-feedback-region`

As a result:

- the field that was just published disappears from the grouped queue
- remaining fields stay visible
- when all groups are gone, the workspace shows `Không còn bài nào chờ xuất bản`

## Technical Notes

### 1. Grouping strategy

The workspace is grouped by field because the backend publish operation runs on `field_id`, not on individual article IDs.

This keeps the UI aligned with the actual publishing model and avoids misleading per-article publish affordances.

### 2. Backend reuse

The UI reuses publish-domain services directly:

- list approved articles via publish service logic
- run publish via the existing publish backend service

No internal HTTP round-trips are used.

### 3. Feedback strategy

The publish wrapper returns an OOB feedback fragment so operators get immediate confirmation of:

- field id
- publish message
- published article count
- generated file count
- failed count

## Verification Evidence

Focused Phase 5 UI tests:

```bash
.venv/bin/python -m pytest tests/test_ui_publishes_workspace.py -q
```

Result:

- `4 passed, 1 warning`

Lint:

```bash
.venv/bin/ruff check src/web/ui_router.py tests/test_ui_publishes_workspace.py
```

Result:

- `All checks passed!`

Full regression:

```bash
.venv/bin/python -m pytest -q
```

Result:

- `224 passed, 1 warning`

## Review Questions

Please review for:

- compliance with `docs/UI_design_guideline.md`
- whether grouping by field is the correct control-plane interaction model
- whether the publish CTA is prominent enough for the final workspace
- correctness of the HTMX `hx-indicator` usage
- whether refreshing the grouped queue region is the right implementation for removing the published field group
- whether direct backend/domain reuse remains appropriate in this monolith UI layer

## Repo Hygiene Status

Phase-end cleanup has already been performed:

- repo-local `__pycache__` directories were removed
- the active `src/web` tree was rechecked to ensure only current templates/routes remain in scope

## Current Status

Status: Ready for architecture review
