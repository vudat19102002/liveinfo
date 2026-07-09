# UI Phase 4 Review Handoff

Date: 2026-04-09

## Review Scope

This handoff is for **UI Phase 4 only**: the Policy Engine Workspace.

Please review only the active files listed below.

## Phase 4 Goal

Build the manager-facing Policy Engine Workspace at `/ui/fields/{id}/policy` using:

- FastAPI
- Jinja2
- TailwindCSS via CDN
- HTMX

Required behaviors implemented in this phase:

- render a field-specific policy workspace
- show a **Policy Snapshot** panel prominently at the top
- show current `Content Filters` in a data-dense management section
- show current `Priority Rules` in a data-dense management section
- show current `Editorial Rules` in a data-dense management section
- add rules via **inline HTMX forms**
- edit rules via **inline replacement** on the existing row/card
- cancel inline edits and restore the read-only row/card
- delete rules directly from the row/card
- refresh the Policy Snapshot after successful mutations using `hx-swap-oob`

## Active Files To Review

Backend/UI wiring:

- `src/web/ui_router.py`
- `src/main.py`

Templates:

- `src/web/templates/base.html`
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

Tests:

- `tests/test_ui_policy_workspace.py`

## Important Review Notes

- this phase follows the same UI constitution as earlier phases: Jinja2 + Tailwind + HTMX only
- there is no React/Vue/custom CSS/custom frontend JS
- stale prototype/root HTML files are not part of the active tree
- review only the active files above
- UI routes reuse backend/domain services directly instead of making internal HTTP calls for reads
- create/update/delete flows use UI-side wrapper routes because the existing policy APIs are JSON-oriented while HTMX needs HTML partial responses

## Workspace Structure

The page at `/ui/fields/{id}/policy` is organized into four primary regions:

1. **Policy Snapshot**
   - current field identity and policy summary
   - high-level counts across the three rule groups
   - top-of-page context that refreshes after mutations

2. **Content Filters**
   - read-only rule rows/cards
   - `+ Thêm Rule` button
   - inline create form region directly below the section
   - inline edit replacement for existing rows/cards

3. **Priority Rules**
   - read-only rule rows/cards
   - `+ Thêm Rule` button
   - inline create form region directly below the section
   - inline edit replacement for existing rows/cards

4. **Editorial Rules**
   - read-only rule rows/cards
   - `+ Thêm Rule` button
   - inline create form region directly below the section
   - inline edit replacement for existing rows/cards

## HTMX Interaction Model

### Create Rule

Each section has a `+ Thêm Rule` button that loads an inline form using a section-specific `hx-get` route.

Examples:

- `GET /ui/partials/fields/{field_id}/policy/content-filters/new`
- `GET /ui/partials/fields/{field_id}/policy/priority-rules/new`
- `GET /ui/partials/fields/{field_id}/policy/editorial-rules/new`

Submit uses section-specific `hx-post` wrapper routes.

On success, the response returns:

- an empty form region reset
- an out-of-band refresh for the mutated section
- an out-of-band refresh for `#policy-snapshot-panel`

### Edit Inline

Each existing rule row/card has a `Sửa` action.

The edit cycle follows this pattern for all three rule groups:

1. read-only row/card is displayed
2. `hx-get` loads the edit form and replaces the row/card with `hx-swap="outerHTML"`
3. `hx-patch` submits the updated rule
4. success returns:
   - the updated read-only row/card in place
   - an out-of-band refresh for `#policy-snapshot-panel`

Examples:

- `GET /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}/edit`
- `PATCH /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}`

Equivalent routes exist for `priority-rules` and `editorial-rules`.

### Cancel Edit

Each inline edit form has a `Hủy` action that restores the read-only row/card via `hx-get`.

Examples:

- `GET /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}`
- `GET /ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}`
- `GET /ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}`

### Delete Rule

Each row/card has a direct delete action using `hx-delete`.

On success, the response returns:

- an out-of-band refresh for the mutated section
- an out-of-band refresh for `#policy-snapshot-panel`

The triggering row/card uses `hx-swap="delete"` so the UI removes it immediately.

## Technical Notes

### 1. Form submission compatibility

The current environment still does not rely on `python-multipart`.

To keep this phase dependency-light and consistent with earlier HTMX phases, the UI wrapper routes parse `application/x-www-form-urlencoded` request bodies directly.

This affects the create and update wrapper routes for:

- `content-filters`
- `priority-rules`
- `editorial-rules`

### 2. Validation and error behavior

Validation errors re-render the inline form with field-level feedback instead of causing a server error.

This includes:

- malformed numeric input such as invalid integer priorities
- service-level validation responses such as duplicate-name conflicts (`409`) that are intentionally re-rendered back into the active form

Missing/stale `field_id` or `rule_id` preserves `404` and is not swallowed into an inline form response.

### 3. Read-only data reuse

The page load, row refresh, and snapshot refresh paths reuse existing policy domain logic from the backend instead of issuing internal HTTP calls.

## Verification Evidence

Focused Phase 4 UI tests:

```bash
.venv/bin/python -m pytest tests/test_ui_policy_workspace.py -q
```

Result:

- `8 passed, 1 warning`

Focused regression slice:

```bash
.venv/bin/python -m pytest \
  tests/test_ui_policy_workspace.py \
  tests/test_ui_ops_dashboard.py \
  tests/test_ui_reviews_queue.py \
  tests/test_ui_field_setup_workspace.py \
  tests/test_policy_api.py -q
```

Result:

- `32 passed, 1 warning`

Lint:

```bash
.venv/bin/ruff check src/web/ui_router.py tests/test_ui_policy_workspace.py
```

Result:

- `All checks passed!`

Full regression:

```bash
.venv/bin/python -m pytest -q
```

Result:

- `220 passed, 1 warning`

## Review Questions

Please review for:

- compliance with `docs/UI_design_guideline.md`
- whether the Policy Snapshot is prominent and appropriately data-dense
- whether inline create + inline edit is the correct interaction model for this control-plane workspace
- correctness of the HTMX `hx-swap-oob` strategy for snapshot refresh
- cleanliness of the read-only → inline edit → save/cancel cycle
- whether direct backend/domain reuse remains appropriate in this monolith UI layer
- whether the form-urlencoded parsing approach is acceptable for this phase

## Repo Hygiene Status

Phase-end cleanup has already been performed:

- repo-local `__pycache__` directories were removed
- the active `src/web` tree was rechecked to ensure only current templates/routes remain in scope
- Phase 3 field templates were re-verified after cleanup to ensure no subagent drift remained in adjacent workspaces

## Current Status

Status: Ready for architecture review
