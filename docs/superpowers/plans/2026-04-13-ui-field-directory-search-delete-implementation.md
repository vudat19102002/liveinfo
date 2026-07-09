# UI Field Directory Search And Delete Implementation Plan

Date: 2026-04-13
Spec: `docs/superpowers/specs/2026-04-13-ui-field-directory-search-delete-design.md`

## Steps

1. Update/add failing tests for search, HTMX partial search, empty-state filtering, and delete behavior.
2. Refactor Field Directory table/empty-state into `src/web/templates/partials/fields/table.html`.
3. Update `src/web/templates/fields/index.html` to include the HTMX search input and table region.
4. Update `src/web/ui_router.py`:
   - accept `q` in `_field_directory_context`
   - filter `Package` query by `name.ilike(...)`
   - return partial HTML for HTMX requests
   - add `DELETE /ui/fields/{field_id}`
5. Verify with focused UI tests, `ruff`, full `pytest -q`.
6. Run repo hygiene cleanup and re-run focused tests.
