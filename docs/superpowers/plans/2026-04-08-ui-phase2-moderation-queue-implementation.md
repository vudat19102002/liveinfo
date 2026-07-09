# UI Phase 2 Moderation Queue Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` (recommended) or `executing-plans` to implement this plan task-by-task. Each task below assumes test-first implementation and must end with repo hygiene cleanup plus verification.

**Goal:** Build the manager-facing Moderation Queue at `/ui/reviews` with real `pending_review` data, HTMX approve/reject interactions, and an HTMX edit drawer, all within the existing FastAPI + Jinja2 + Tailwind + HTMX architecture.

**Architecture:** Extend `src/web/ui_router.py` with a reviews page and HTMX partial routes. Reuse `base.html` for shared navigation. Render the queue list and edit drawer as separate regions, and use HTMX fragments to update only the affected article card or action cluster. Reuse backend review-domain behavior and existing API endpoints for approve/reject/edit operations rather than introducing frontend-only state.

**Tech Stack:** FastAPI, Jinja2, TailwindCSS via CDN, HTMX, pytest

---

## File Map

### New files to create

- `src/web/templates/reviews/queue.html`
  - full Moderation Queue page shell
- `src/web/templates/partials/reviews/list.html`
  - queue list fragment
- `src/web/templates/partials/reviews/article_card.html`
  - single article card fragment
- `src/web/templates/partials/reviews/reject_actions.html`
  - default review action cluster
- `src/web/templates/partials/reviews/reject_form.html`
  - inline reject form fragment
- `src/web/templates/partials/reviews/edit_drawer.html`
  - edit drawer fragment
- `src/web/templates/partials/reviews/edit_drawer_empty.html`
  - empty drawer/reset fragment
- `tests/test_ui_reviews_queue.py`
  - route-level tests for reviews UI and fragments

### Existing files to modify

- `src/web/ui_router.py`
  - add `/ui/reviews` page and HTMX partial routes
- `src/web/templates/base.html`
  - ensure `Moderation Queue` nav state works correctly from reviews page
- `src/main.py`
  - expected to remain unchanged unless route wiring needs a small adjustment

---

## Task 1: Add failing UI tests for the reviews page and HTMX fragments

**Files:**
- Create: `tests/test_ui_reviews_queue.py`

- [ ] **Step 1: Write RED tests for `/ui/reviews` and fragment routes**

Add tests covering at minimum:

- `/ui/reviews` returns `200` and HTML
- page contains:
  - `Moderation Queue`
  - article title
  - `summary`
  - `edited_content`
- article card markup includes:
  - a green approve button with `hx-post="/reviews/{id}/approve"`
  - a red reject button with `hx-get="/ui/partials/reviews/{id}/reject-form"`
  - a yellow edit button with `hx-get="/ui/partials/reviews/{id}/edit-drawer"`
- `GET /ui/partials/reviews/{id}/reject-form` returns:
  - required text input
  - placeholder `Nhập lý do loại...`
  - `Xác nhận Loại`
  - `Hủy`
- `GET /ui/partials/reviews/{id}/edit-drawer` returns:
  - textarea prefilled with `edited_content`
  - save action targeting `PATCH /reviews/{id}/content`
- `GET /ui/partials/reviews/edit-drawer/empty` returns an empty drawer shell

Test data should seed real `pending_review` articles in a temporary DB, following the same pattern used in existing API/UI tests.

- [ ] **Step 2: Run tests to confirm RED**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_reviews_queue.py -q
```

Expected: FAIL because `/ui/reviews` and its HTMX routes do not exist yet.

---

## Task 2: Implement backend UI routes and data-loading helpers

**Files:**
- Modify: `src/web/ui_router.py`

- [ ] **Step 1: Add review queue data helpers**

Add lightweight helpers or service reuse for loading:

- all `pending_review` articles
- package/field names for display
- a single article by `id` for reject/edit partial routes

Use direct backend reuse or DB-backed helpers inside `ui_router.py`. Do not make internal HTTP calls.

- [ ] **Step 2: Add page and fragment routes**

Add routes:

- `GET /ui/reviews`
- `GET /ui/partials/reviews/list`
- `GET /ui/partials/reviews/{article_id}/reject-form`
- `GET /ui/partials/reviews/{article_id}/reject-actions`
- `GET /ui/partials/reviews/{article_id}/edit-drawer`
- `GET /ui/partials/reviews/edit-drawer/empty`

Each route should return `TemplateResponse` with only the fragment needed for HTMX updates.

- [ ] **Step 3: Re-run tests and move toward GREEN incrementally**

Run focused tests after the routes exist:

```bash
.venv/bin/python -m pytest tests/test_ui_reviews_queue.py -q
```

---

## Task 3: Build the reviews page shell and queue list templates

**Files:**
- Create: `src/web/templates/reviews/queue.html`
- Create: `src/web/templates/partials/reviews/list.html`
- Create: `src/web/templates/partials/reviews/article_card.html`
- Modify: `src/web/templates/base.html` (only if needed for active nav state)

- [ ] **Step 1: Build the page shell**

The page should:

- extend `base.html`
- mark `Moderation Queue` active in navigation
- use a two-region layout on desktop:
  - left: review list
  - right: edit drawer target
- stack cleanly on mobile

- [ ] **Step 2: Build the list and article card partials**

Each article card should show:

- title
- field/package name
- AI summary
- edited content
- a dedicated actions region

Cards must have a stable wrapper class/id for HTMX removal, e.g. `.article-card`.

- [ ] **Step 3: Re-run focused tests**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_reviews_queue.py -q
```

Expected: page structure and queue content tests should pass once templates are in place.

---

## Task 4: Implement HTMX approve/reject action fragments

**Files:**
- Create: `src/web/templates/partials/reviews/reject_actions.html`
- Create: `src/web/templates/partials/reviews/reject_form.html`
- Modify: `src/web/templates/partials/reviews/article_card.html`
- Modify: `src/web/ui_router.py`

- [ ] **Step 1: Implement default action cluster**

The default actions fragment should include:

- green `Approve` button
  - `hx-post="/reviews/{id}/approve"`
  - `hx-target="closest .article-card"`
  - `hx-swap="outerHTML"`
- red `Reject` button
  - `hx-get="/ui/partials/reviews/{id}/reject-form"`
  - target only the local actions area
- yellow `Edit` button
  - `hx-get="/ui/partials/reviews/{id}/edit-drawer"`
  - target the drawer region

- [ ] **Step 2: Implement inline reject form**

The reject form fragment must render:

- required input
- placeholder `Nhập lý do loại...`
- `Xác nhận Loại`
- `Hủy`

The form should submit to:

- `hx-post="/reviews/{id}/reject"`
- `hx-target="closest .article-card"`
- `hx-swap="outerHTML"`

The cancel action must restore the default action cluster via `reject-actions` fragment.

- [ ] **Step 3: Add or reuse a minimal empty-removal response if needed**

If backend approve/reject endpoints currently return JSON instead of HTML and cannot directly remove cards via HTMX, add a small UI-side strategy that preserves the contract cleanly (for example, HTMX-compatible response handling via dedicated UI wrapper endpoints if necessary). Prefer the smallest change that keeps API semantics stable.

- [ ] **Step 4: Re-run focused tests**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_reviews_queue.py -q
```

---

## Task 5: Implement edit drawer fragments and save flow wiring

**Files:**
- Create: `src/web/templates/partials/reviews/edit_drawer.html`
- Create: `src/web/templates/partials/reviews/edit_drawer_empty.html`
- Modify: `src/web/templates/reviews/queue.html`
- Modify: `src/web/ui_router.py`

- [ ] **Step 1: Add drawer target region to the page**

The page should render an empty drawer target by default. Use a dedicated target id such as `review-edit-drawer`.

- [ ] **Step 2: Implement populated drawer partial**

The drawer should contain:

- title/context for the article
- textarea with current `edited_content`
- save button submitting to `PATCH /reviews/{id}/content`
- close/cancel action that resets the drawer using `edit-drawer/empty`

- [ ] **Step 3: Decide and implement post-save behavior**

After save, the system must:

- refresh the article card content to show the latest `edited_content`
- reset/close the drawer

Choose the smallest server-rendered HTMX pattern that stays within the no-custom-JS rule.

- [ ] **Step 4: Re-run focused tests**

Run:

```bash
.venv/bin/python -m pytest tests/test_ui_reviews_queue.py -q
```

---

## Task 6: Verify, clean repo artifacts, and regression-check Phase 2

**Files:**
- all touched files above

- [ ] **Step 1: Run focused verification**

```bash
.venv/bin/python -m pytest tests/test_ui_reviews_queue.py -q
```

- [ ] **Step 2: Run lint for touched files**

```bash
.venv/bin/ruff check src/web/ui_router.py tests/test_ui_reviews_queue.py
```

- [ ] **Step 3: Run broader regression**

```bash
.venv/bin/python -m pytest -q
```

- [ ] **Step 4: Repo hygiene cleanup (mandatory)**

Before calling the phase complete:

- remove any stale prototype files created during implementation
- ensure no duplicate template files exist outside active paths
- remove repo-local cache/artifact noise if safely removable
- confirm active review UI files are only the intended ones

- [ ] **Step 5: Post-clean verification**

Re-run at least:

```bash
.venv/bin/python -m pytest tests/test_ui_reviews_queue.py -q
```

If cleanup touched shared files, rerun full regression again.

---

## Expected End State

After Phase 2:

- `/ui/reviews` exists and renders a real moderation queue
- article cards show summary and edited content
- approve uses HTMX and removes cards immediately
- reject uses inline replacement form and removes cards immediately after confirmation
- edit opens in a drawer and supports saving updated content
- focused UI tests pass
- repo remains clean, with no stale prototype files left behind
