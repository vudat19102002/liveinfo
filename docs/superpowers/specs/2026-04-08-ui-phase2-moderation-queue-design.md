# UI Phase 2 Moderation Queue Design

**Goal:** Build the manager-facing Moderation Queue at `/ui/reviews` using Jinja2, TailwindCSS, and HTMX. The page should show `pending_review` articles, support inline HTMX approve/reject flows, and provide an HTMX-driven edit drawer for updating `edited_content`.

**Architecture:** Extend the existing server-rendered UI router in `src/web/ui_router.py`. Reuse the shared `base.html` layout from Phase 1 and add a new reviews workspace page plus HTMX partials. The page should render the pending-review list and a dedicated edit drawer region. Approve and reject should remove the reviewed article card immediately from the queue after success. Reject uses inline replacement within the action area; edit uses a drawer panel.

**Tech Stack:** FastAPI, Jinja2, TailwindCSS via CDN, HTMX, pytest

---

## Scope

Phase 2 includes:

- `GET /ui/reviews`
- rendering of `pending_review` articles with `summary` and `edited_content`
- HTMX approve action
- HTMX reject inline replacement flow
- HTMX edit drawer flow
- route-level UI tests for review queue interactions

Phase 2 does not include:

- moderation filters/search/sort
- bulk actions
- rich text editing
- frontend auth
- publish workspace UI changes

## Required UI Behavior

### Reviews Page

The reviews page should:

- extend `base.html`
- highlight `Moderation Queue` in the shared navigation
- display a queue of `pending_review` articles only
- display at minimum:
  - article title
  - field/package name
  - AI summary
  - edited content
  - review actions

### Approve Flow

Each article card should include a green `Approve` button.

Behavior:

- use `hx-post="/reviews/{id}/approve"`
- target the current article card container
- swap `outerHTML`
- server returns an empty/success removal partial so the card disappears immediately from the queue

### Reject Flow

The reject interaction must use inline replacement with HTMX.

State 1:

- normal red `Reject` button is visible

State 2:

- clicking `Reject` swaps just the action region into a compact inline form containing:
  - a required text input with placeholder `Nhập lý do loại...`
  - a confirmation button `Xác nhận Loại`
  - a cancel button `Hủy`

State 3:

- clicking `Xác nhận Loại` submits to `hx-post="/reviews/{id}/reject"`
- the reviewed article card is removed from the queue immediately on success
- clicking `Hủy` restores the original action buttons

### Edit Flow

The edit interaction must use a drawer, not inline editing.

Behavior:

- clicking the yellow `Edit` button loads an edit drawer via HTMX into a dedicated drawer target region on the page
- the drawer contains:
  - article title/context
  - a textarea pre-filled with `edited_content`
  - a save button that submits to `PATCH /reviews/{id}/content`
  - a cancel/close action
- after a successful save:
  - the article card content should refresh to show updated `edited_content`
  - the drawer can either close immediately or show a saved state, but the page must remain HTMX-driven with no custom JS

## Route Structure

Required new routes in `src/web/ui_router.py`:

- `GET /ui/reviews`
  - full Moderation Queue page
- `GET /ui/partials/reviews/list`
  - queue list fragment
- `GET /ui/partials/reviews/{article_id}/reject-form`
  - inline reject form fragment
- `GET /ui/partials/reviews/{article_id}/reject-actions`
  - original reject/approve/edit action cluster fragment
- `GET /ui/partials/reviews/{article_id}/edit-drawer`
  - edit drawer fragment
- `GET /ui/partials/reviews/edit-drawer/empty`
  - empty drawer fragment used for closing/reset

## Template Structure

Recommended additions:

- `src/web/templates/reviews/queue.html`
- `src/web/templates/partials/reviews/list.html`
- `src/web/templates/partials/reviews/article_card.html`
- `src/web/templates/partials/reviews/reject_actions.html`
- `src/web/templates/partials/reviews/reject_form.html`
- `src/web/templates/partials/reviews/edit_drawer.html`
- `src/web/templates/partials/reviews/edit_drawer_empty.html`

## Data Strategy

The Moderation Queue UI must be backed by real backend data.

Recommended backend reuse:

- use existing review-domain service/API behavior for pending review listing
- do not invent frontend-only state
- do not perform internal HTTP calls when server-side service reuse is available

The UI may internally reuse existing review service functions or lightweight DB-backed helpers inside the UI router, but it must reflect real `pending_review` records.

## HTMX Strategy

### Page Composition

`/ui/reviews` should render:

- a queue list region
- an edit drawer region

### Approve

Recommended attributes:

- `hx-post`
- `hx-target="closest .article-card"`
- `hx-swap="outerHTML"`

### Reject

Recommended attributes:

- initial reject button:
  - `hx-get="/ui/partials/reviews/{id}/reject-form"`
  - target the small actions container only
- cancel button:
  - `hx-get="/ui/partials/reviews/{id}/reject-actions"`
- submit form:
  - `hx-post="/reviews/{id}/reject"`
  - target `closest .article-card`
  - swap `outerHTML`

### Edit Drawer

Recommended attributes:

- edit button:
  - `hx-get="/ui/partials/reviews/{id}/edit-drawer"`
  - target the drawer region
- cancel drawer:
  - `hx-get="/ui/partials/reviews/edit-drawer/empty"`
- save form:
  - `hx-patch="/reviews/{id}/content"`
  - update card content and reset drawer using HTMX partial responses

## Layout Direction

The page should match the enterprise control-plane style from the UI guideline:

- light background
- dense card layout
- compact text sizing
- clear semantic action colors
- desktop layout can use two columns:
  - left: queue cards
  - right: edit drawer
- mobile layout should stack gracefully

## Testing Strategy

Add focused UI tests for:

- `/ui/reviews` returns `200`
- page contains queue title and navigation
- page renders pending-review article data
- approve button exposes correct HTMX attributes
- reject button exposes reject-form swap behavior
- reject form fragment contains required input and action buttons
- edit button exposes drawer-loading HTMX attributes
- edit drawer fragment contains textarea and save action

## Success Criteria

Phase 2 is complete when:

- a manager can open `/ui/reviews`
- pending-review articles are visible with summary and edited content
- approve removes an article from the list without full page reload
- reject uses inline replacement form and removes the article on confirmation
- edit opens in a drawer and supports saving updated content
- UI tests for the queue page and fragments pass
