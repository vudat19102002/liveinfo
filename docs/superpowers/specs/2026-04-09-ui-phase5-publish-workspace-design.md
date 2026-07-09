# UI Phase 5 Publish Workspace Design

Date: 2026-04-09

## Goal

Build Module E: Publish Workspace at `/ui/publishes` using FastAPI, Jinja2, TailwindCSS, and HTMX.

## Scope

Phase 5 completes the final manager-facing workspace in the UI constitution.

The page must:

- list approved-but-unpublished articles
- group articles by field
- show a field-level publish action for each group
- use HTMX to run publish without a full page refresh
- show a loading indicator while XML generation is running
- remove the field group from the screen when publish succeeds, or show a no-pending empty state when nothing remains

## UX Model

The workspace is grouped by field because publish is a field-level operation in the backend.

Each field group includes:

- field header with field name
- approved article count
- article list
- large `Xuất bản Field này` action

## HTMX Interaction Model

The publish button must use:

- `hx-post="/ui/partials/publishes/{field_id}/run"`
- `hx-indicator` pointing to a field-local spinner indicator

The interaction should refresh the grouped publish list via HTMX so the just-published field disappears from the page.

A feedback region may be updated out-of-band to show publish results.

## Template Structure

- `src/web/templates/publishes/workspace.html`
- `src/web/templates/partials/publishes/groups_section.html`
- `src/web/templates/partials/publishes/field_group.html`
- `src/web/templates/partials/publishes/feedback.html`

## Router Structure

- `GET /ui/publishes`
- `POST /ui/partials/publishes/{field_id}/run`

The UI router should reuse backend/domain services directly and should not make internal HTTP requests.

## Data Requirements

The workspace must show for each article at minimum:

- title
- summary
- edited content
- approved timestamp when available

The workspace must also show the field name for each group.

## Testing

Add UI tests for:

- `/ui/publishes` renders grouped approved articles
- publish button uses the required HTMX wiring including `hx-indicator`
- running the publish wrapper updates the publish groups region and removes the field group on success
- empty-state rendering when no approved articles remain
