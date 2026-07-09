# UI Field Directory Search And Delete Design

Date: 2026-04-13

## Purpose

Add two manager-facing capabilities to the Field Directory at `/ui/fields`:

- live search by Field name using HTMX
- delete a Field directly from the directory

## Scope

This batch changes only the Field Directory UI/router behavior.

No database schema changes.
No changes to other workspaces beyond links/empty-state behavior inside the Field Directory.

## Changes

### 1. HTMX Search

- `GET /ui/fields` will accept optional query param `q`
- `_field_directory_context(...)` will also accept `q`
- when `q` is present, the page will filter `Package.name` via `ilike("%q%")`
- if the request is HTMX, the route will return only the table/empty-state partial
- the Field Directory page will render a search input above the table
- the table + empty-state area will be extracted into:
  - `src/web/templates/partials/fields/table.html`

### 2. Delete Field

- add `DELETE /ui/fields/{field_id}`
- delete the matching `Package` and commit
- return empty HTML response so HTMX can remove the row
- add a delete action in the Field Directory table row
- use `hx-confirm` for destructive confirmation

## UX Notes

- search should feel lightweight and immediate, using delayed HTMX keyup
- empty state should still work correctly when search returns no results
- delete action must remain visually secondary to `Thiết lập`
- delete must clearly warn that config data goes with the Field

## Testing

Add/adjust UI tests for:

- `/ui/fields?q=...` full-page filtering
- HTMX partial search response
- search empty-state behavior
- delete route removes field from DB
- delete button wiring exists in the table

## Success Criteria

- users can search fields without page reload friction
- users can delete a field from the directory with confirmation
- HTMX partial updates work correctly
- full regression remains green
