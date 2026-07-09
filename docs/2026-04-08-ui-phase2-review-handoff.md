# UI Phase 2 Review Handoff

Date: 2026-04-08

## Review Scope

This handoff is for **UI Phase 2 only**: the Moderation Queue workspace.

Please review only the active files listed below.

## Phase 2 Goal

Build the manager-facing Moderation Queue at `/ui/reviews` using:

- FastAPI
- Jinja2
- TailwindCSS via CDN
- HTMX

Required behaviors implemented in this phase:

- render `pending_review` articles only
- show article title, field/package name, AI summary, and edited content
- `Approve` action removes the article card immediately
- `Reject` uses inline replacement with a reason input form
- `Edit` opens a drawer and supports saving updated content

## Active Files To Review

Backend/UI wiring:

- `src/web/ui_router.py`
- `src/reviews/router.py`
- `src/main.py`

Templates:

- `src/web/templates/base.html`
- `src/web/templates/reviews/queue.html`
- `src/web/templates/partials/reviews/list.html`
- `src/web/templates/partials/reviews/article_card.html`
- `src/web/templates/partials/reviews/reject_actions.html`
- `src/web/templates/partials/reviews/reject_form.html`
- `src/web/templates/partials/reviews/edit_drawer.html`
- `src/web/templates/partials/reviews/edit_drawer_empty.html`

Tests:

- `tests/test_ui_reviews_queue.py`

## Important Review Notes

- stale prototype/root HTML files under `src/web/` were removed during repo hygiene cleanup
- review only the template files under `src/web/templates/...`
- the UI implementation does **not** use React/Vue/custom CSS/custom frontend JS
- HTMX is used for all interactive moderation actions
- server-side UI routes reuse backend/domain logic directly instead of making internal HTTP calls for reads

## Approve / Reject / Edit Behavior

### Approve

The green `Approve` button uses:

- `hx-post="/reviews/{id}/approve"`
- `hx-target="closest .article-card"`
- `hx-swap="delete"`

This removes the article card from the queue immediately after success.

### Reject

The red `Reject` button uses inline replacement:

1. initial button loads the reject form fragment
2. the fragment renders:
   - required reason input
   - `Xác nhận Loại`
   - `Hủy`
3. submit uses:
   - `hx-post="/reviews/{id}/reject"`
   - `hx-target="closest .article-card"`
   - `hx-swap="delete"`

### Edit Drawer

The yellow `Edit` button loads a drawer into a dedicated drawer region.

The drawer contains:

- article context
- textarea prefilled with `edited_content`
- save action
- cancel/close action

Save flow is implemented via a UI-side wrapper route:

- `POST /ui/partials/reviews/{id}/save-edit`

That wrapper:

- updates content through backend review-domain logic
- returns an out-of-band article card refresh plus an empty drawer reset

## Technical Note: Form Submission Compatibility

The current environment does not provide `python-multipart`.

To avoid adding a new dependency in this phase, the implementation supports HTMX form submissions by parsing `application/x-www-form-urlencoded` request bodies directly where needed.

This affects:

- `src/web/ui_router.py` save-edit wrapper
- `src/reviews/router.py` reject endpoint

The JSON API contract remains compatible with existing tests.

## Verification Evidence

Focused Phase 2 UI tests:

```bash
.venv/bin/python -m pytest tests/test_ui_reviews_queue.py -q
```

Result:

- `4 passed, 1 warning`

Lint:

```bash
.venv/bin/ruff check src/web/ui_router.py src/reviews/router.py tests/test_ui_reviews_queue.py
```

Result:

- `All checks passed!`

Full regression:

```bash
.venv/bin/python -m pytest -q
```

Result:

- `204 passed, 1 warning`

## Review Questions

Please review for:

- compliance with `docs/UI_design_guideline.md`
- correctness of HTMX action wiring
- cleanliness of the drawer + inline reject interaction model
- whether the direct service/domain reuse is appropriate for this monolith UI layer
- whether the form-urlencoded compatibility workaround is acceptable for this phase

## Current Status

Status: Ready for architecture review
