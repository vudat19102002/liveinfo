# UI Phase 3 Field Setup Workspace Design

**Goal:** Build the Field Setup Workspace at `/ui/fields/{id}/setup` using Jinja2, TailwindCSS, and HTMX. The page should let operators assess field readiness, manage sources, manage schedule slots, and trigger field activation/pause from a single control-plane screen.

**Architecture:** Extend the server-rendered UI router with a field setup page and HTMX partial routes. Reuse `base.html`, render a full setup workspace page, and keep all source/slot configuration inline on the page. Use HTMX fragment responses plus `hx-swap-oob` to refresh the Readiness Panel whenever source or slot configuration changes.

**Tech Stack:** FastAPI, Jinja2, TailwindCSS via CDN, HTMX, pytest

---

## Scope

Phase 3 includes:

- `GET /ui/fields/{field_id}/setup`
- a Readiness Panel showing blockers, warnings, and activation state
- Sources management section
  - sources table
  - inline add form
  - update/delete interactions as needed for MVP control-plane editing
- Schedule Slots management section
  - slots table
  - inline add form
  - update/delete interactions as needed for MVP control-plane editing
- activation/pause actions surfaced in the workspace
- HTMX-driven partial updates
- `hx-swap-oob` readiness refresh after configuration changes

Phase 3 does not include:

- a generic fields index UI
- advanced bulk editing
- schedule visual timeline views
- policy engine UI (covered by later phase)
- custom JavaScript beyond HTMX

## Required Page Structure

The page must include three main regions:

1. **Readiness Panel**
2. **Sources Section**
3. **Schedule Slots Section**

This is a data-dense B2B SaaS configuration workspace, so all major controls should remain visible on one page.

## Readiness Panel

The readiness panel must appear prominently near the top of the page.

It should display:

- overall readiness state
- whether the field is ready for activation
- blockers
- warnings
- suggestions (if available)
- current field status (`active`, `paused`, `inactive`)
- actions for `Activate` and `Pause`

Design rule:

- use semantic colors from the UI constitution
- blockers should be visually distinct from warnings
- the panel must refresh whenever sources or slots change

## Sources Section

The Sources section should include:

- a compact table of current sources
- a CTA button such as `+ Thêm Nguồn`
- an inline form region directly under the table or replacing the CTA row

Each source row should show enough operational detail to be useful, such as:

- source name
- platform
- source kind
- collection method
- entry value
- priority
- enabled state
- trust tier
- experimental state

Inline form behavior:

- clicking `+ Thêm Nguồn` loads an inline source form using HTMX
- submitting the form adds a new row to the table
- the inline form resets/closes after success
- the readiness panel updates via `hx-swap-oob`

## Schedule Slots Section

The Schedule Slots section should include:

- a compact table of current slots
- a CTA button such as `+ Thêm Mốc lịch`
- an inline form region directly under the table or replacing the CTA row

Each slot row should show enough scheduling detail to be operationally useful, such as:

- slot name
- active state
- deadline time
- timezone
- delivery target
- collection window hours
- cutoff minutes before deadline
- dedup lookback hours

Inline form behavior:

- clicking `+ Thêm Mốc lịch` loads an inline slot form using HTMX
- submitting the form adds a new row to the table
- the inline form resets/closes after success
- the readiness panel updates via `hx-swap-oob`

## HTMX Interaction Model

### Readiness Refresh

This is the key interaction contract for Phase 3.

Whenever a source or slot is created, updated, deleted, activated, or paused:

- the local section should update only where needed
- the Readiness Panel must refresh using `hx-swap-oob`

This preserves operator context while keeping readiness feedback real-time.

### Source Form

Recommended interaction pattern:

- `GET` fragment route to render the inline add form
- `POST` UI wrapper route to submit the source
- response returns:
  - updated source table fragment or appended row
  - reset/closed form region
  - refreshed readiness panel via OOB swap

### Slot Form

Recommended interaction pattern:

- `GET` fragment route to render the inline add form
- `POST` UI wrapper route to submit the slot
- response returns:
  - updated slot table fragment or appended row
  - reset/closed form region
  - refreshed readiness panel via OOB swap

### Activation Actions

The readiness panel should expose:

- `Activate`
- `Pause`

Recommended behavior:

- action posts to backend-compatible field activation/pause behavior
- panel updates in place after success/failure
- on failed activation, blockers remain visible without full-page reload

## Route Structure

Required UI routes should include:

- `GET /ui/fields/{field_id}/setup`
  - full workspace page
- `GET /ui/partials/fields/{field_id}/readiness-panel`
- `GET /ui/partials/fields/{field_id}/sources-table`
- `GET /ui/partials/fields/{field_id}/source-form`
- `GET /ui/partials/fields/{field_id}/source-form/empty`
- `GET /ui/partials/fields/{field_id}/slots-table`
- `GET /ui/partials/fields/{field_id}/slot-form`
- `GET /ui/partials/fields/{field_id}/slot-form/empty`

Possible UI wrapper mutation routes if needed for HTML responses:

- `POST /ui/fields/{field_id}/sources/create`
- `POST /ui/fields/{field_id}/slots/create`
- `POST /ui/fields/{field_id}/activate`
- `POST /ui/fields/{field_id}/pause`

Exact route names can vary, but the pattern must remain server-rendered and HTMX-friendly.

## Template Structure

Recommended additions:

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

## Data Strategy

The Field Setup UI must reuse real backend field data.

Use existing backend/domain behavior for:

- field workspace data
- sources CRUD
- slots CRUD
- readiness evaluation
- activate/pause actions

Do not make internal HTTP calls when server-side service reuse or UI wrapper routes can call backend services directly.

## Testing Strategy

Add focused UI tests for:

- `/ui/fields/{id}/setup` returns `200`
- page contains readiness panel, sources section, and slots section
- readiness panel reflects blockers/warnings from seeded field setup
- source form fragment loads correctly
- slot form fragment loads correctly
- source create wrapper returns HTML that can update sources + readiness
- slot create wrapper returns HTML that can update slots + readiness
- activation/pause actions update readiness/status region correctly

## Success Criteria

Phase 3 is complete when:

- a manager can open `/ui/fields/{id}/setup`
- readiness is visible and understandable
- sources can be added inline
- schedule slots can be added inline
- readiness updates in real time via HTMX/OOB swaps
- activate/pause actions are available from the workspace
- focused UI tests pass
