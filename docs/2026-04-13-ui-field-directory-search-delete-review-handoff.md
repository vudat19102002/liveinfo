# UI Field Directory Search Delete Review Handoff

Date: 2026-04-13

## Review Scope

This handoff is for the focused UI batch that adds **Search** and **Delete** capabilities to the Field Directory at `/ui/fields`.

Please review only the active files listed below.

## Goal Of This Batch

Improve the `Field Directory` so operators can:

- quickly find a Field by name without manually scanning the full list
- delete a Field directly from the directory when it is no longer needed
- stay within a smooth HTMX workflow without page reload-heavy interactions

This batch is intentionally scoped to UI and router behavior only.

No database schema changes.
No new backend domain model changes.

## Active Files To Review

Backend/UI wiring:

- `src/web/ui_router.py`
- `src/main.py`

Templates:

- `src/web/templates/fields/index.html`
- `src/web/templates/partials/fields/table.html`
- `src/web/templates/fields/new.html`

Tests:

- `tests/test_ui_field_directory.py`
- `tests/test_ui_field_setup_workspace.py`
- `tests/test_ui_ops_dashboard.py`

Docs:

- `docs/superpowers/specs/2026-04-13-ui-field-directory-search-delete-design.md`
- `docs/superpowers/plans/2026-04-13-ui-field-directory-search-delete-implementation.md`

## What Was Changed

### 1. Search was added to `/ui/fields`

Updated:

- `src/web/ui_router.py`
- `src/web/templates/fields/index.html`
- `src/web/templates/partials/fields/table.html`

Changes:

- `GET /ui/fields` now accepts optional query param `q`
- `_field_directory_context(...)` now filters `Package.name` using `ilike("%q%")` when `q` is present
- the directory page now includes a search input above the table
- search input uses HTMX:
  - `hx-get="/ui/fields"`
  - `hx-trigger="keyup changed delay:500ms, search"`
  - `hx-target="#fields-table-region"`
  - `hx-push-url="true"`
- the current query is preserved in the input using `value="{{ q }}"`

Effect:

- users can search Fields by name in-place
- the browser URL tracks the current search state
- the interaction stays lightweight and control-plane friendly

### 2. Table region was extracted into a reusable partial

Added:

- `src/web/templates/partials/fields/table.html`

Changes:

- the Field table and both empty states now live in one shared partial
- full page render and HTMX search updates reuse the same table markup
- partial root is:
  - `id="fields-table-region"`

Effect:

- eliminates duplicate template logic
- keeps HTMX partial rendering and full-page rendering consistent

### 3. Search results now support HTMX partial responses

Updated:

- `src/web/ui_router.py`

Changes:

- if request header `HX-Request: true` is present, `GET /ui/fields` returns only:
  - `partials/fields/table.html`
- standard browser requests still render full page:
  - `fields/index.html`

Effect:

- HTMX updates replace only the table region
- avoids re-rendering the full layout on each search keystroke

### 4. Delete Field action was added

Updated:

- `src/web/ui_router.py`
- `src/web/templates/partials/fields/table.html`

Changes:

- added route:
  - `DELETE /ui/fields/{field_id}`
- router loads `Package`, deletes it, commits, then returns:
  - `HTMLResponse("")`
- each row now has a `Xoá` button using HTMX:
  - `hx-delete="/ui/fields/{{ item.id }}"`
  - `hx-confirm="Bạn có chắc chắn muốn xoá vĩnh viễn Lĩnh vực này cùng toàn bộ dữ liệu cấu hình của nó không?"`
  - `hx-target="closest tr"`
  - `hx-swap="outerHTML swap:1s"`

Effect:

- row disappears smoothly after successful delete
- user gets a confirmation step before destructive action
- no extra JS is required

### 5. Empty states are now search-aware

Updated:

- `src/web/templates/partials/fields/table.html`

Changes:

- default empty state still handles the case where there are no Fields at all
- new search-specific empty state now appears when `q` exists but there are no matches
- message now explicitly reflects the user query

Effect:

- search failure no longer looks like a broken or blank page
- user gets clear feedback that no matching Field exists

## Technical Notes

### Delete semantics

This implementation deletes the `Package` record directly via SQLAlchemy ORM.

The current model layer already uses cascade relationships / foreign keys for field-owned configuration objects such as:

- sources
- slots
- policy rules
- other package-owned child records

Please review whether the current delete affordance is acceptable from a product-risk perspective, not only from a technical one.

### HTMX search behavior

Search is intentionally server-rendered and debounced.

No custom JavaScript was introduced.

This keeps the interaction aligned with the existing LiveInfo UI architecture:

- FastAPI
- Jinja2
- Tailwind
- HTMX

## Verification Evidence

Focused field directory tests:

```bash
.venv/bin/python -m pytest tests/test_ui_field_directory.py -q
```

Result:

- `5 passed, 1 warning`

Focused regression slice:

```bash
.venv/bin/python -m pytest \
  tests/test_ui_field_directory.py \
  tests/test_ui_field_setup_workspace.py \
  tests/test_ui_ops_dashboard.py -q
```

Result:

- `23 passed, 1 warning`

Lint:

```bash
.venv/bin/ruff check \
  src/web/ui_router.py \
  tests/test_ui_field_directory.py \
  tests/test_ui_field_setup_workspace.py \
  tests/test_ui_ops_dashboard.py
```

Result:

- `All checks passed!`

Full regression:

```bash
.venv/bin/python -m pytest -q
```

Result:

- `236 passed, 1 warning`

Repo hygiene post-check:

- removed repo-local `__pycache__`
- re-ran `tests/test_ui_field_directory.py -q`
- result remained green:
  - `5 passed, 1 warning`

## Review Questions

Please review specifically for:

1. whether search belongs directly in the Field Directory header, or should move into a denser filter bar later
2. whether delete should remain a row-level action, or should be gated harder for a manager-facing control plane
3. whether the current search empty state is clear enough for operators
4. whether HTMX partial rendering for the table region is the right level of interaction granularity
5. whether the visual hierarchy of `Thiết lập / Policy / Xuất bản / Xoá` feels correct after adding one more row action

## Current Status

Status: Ready for architecture review
