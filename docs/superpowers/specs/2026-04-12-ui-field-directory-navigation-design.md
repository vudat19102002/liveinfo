# UI Field Directory Navigation Design

Date: 2026-04-12

## Purpose

This spec closes the current navigation gap in the manager-facing UI.

Today, users can create a Field and land on its setup page, but they do not have a clear way to:

- see all existing Fields in one place
- move from one Field to another
- open Setup / Policy / Publish workflows without manually editing `field_id` in the browser URL

The goal of this batch is to introduce a proper Field Directory workspace that becomes the navigation hub for all Field-specific workspaces.

## Problem Statement

The current UI has a functional backend and multiple Field-specific pages:

- `/ui/fields/{id}/setup`
- `/ui/fields/{id}/policy`
- `/ui/publishes`

However, the control-plane UX has a major gap:

- users must know a Field ID in advance
- users may need to manually type or edit URLs
- sidebar links for Setup / Policy depend on the current page context instead of a discoverable field list
- the Create Field flow does not naturally connect into ongoing field management after the initial redirect

This is operationally confusing and below the expected standard for a B2B control plane.

## Goals

This batch must:

- add a dedicated Field Directory page at `/ui/fields`
- list all Fields in a clear, data-dense table/card view
- provide direct actions per Field:
  - `Thiết lập`
  - `Policy`
  - `Xuất bản`
- connect the new page to existing flows so users never need to type `field_id` manually
- preserve the existing Create Field redirect to `/ui/fields/{id}/setup`
- make it easy to return from a Field-specific page back to the Field Directory

## Non-Goals

This batch does not:

- redesign Field Setup internals
- redesign Policy Engine internals
- redesign Publish Workspace grouping behavior
- add search, sorting, filtering, pagination, or bulk actions for Fields
- add auth/permissions

These may be future enhancements, but are intentionally out of scope here.

## Recommended Approach

### Option A — Add a small Field list block to Ops only

Pros:

- fastest to implement
- minimal code changes

Cons:

- does not create a proper navigation home for Field management
- overloads Ops Dashboard with another responsibility
- still leaves sidebar semantics awkward

### Option B — Add a dedicated Field Directory at `/ui/fields` (Recommended)

Pros:

- solves navigation at the root
- gives the control plane a natural management hub
- scales better as Field-related workflows grow
- matches B2B SaaS / control-plane expectations much better

Cons:

- slightly more implementation work than a small Ops-only patch

### Option C — Redirect Setup/Policy menu items to the most recent field

Pros:

- very small change

Cons:

- confusing and stateful
- hides the list of available Fields
- still does not help users discover or switch Fields

## Chosen Design

Use **Option B**.

The UI will gain a new page at `/ui/fields` that acts as the central entry point for all Field-specific work.

## Information Architecture

### New page

- `GET /ui/fields`
- title: `Danh mục Field`
- role: central management hub for Field creation and navigation

### Existing pages kept

- `GET /ui/fields/new`
- `GET /ui/fields/{id}/setup`
- `GET /ui/fields/{id}/policy`
- `GET /ui/publishes`

### Navigation model after this change

- sidebar item `Cấu hình Nguồn & Lịch` points to `/ui/fields`
- sidebar item `Cấu hình AI (Policy)` also points to `/ui/fields`
  - because Policy is field-scoped and should be chosen from the directory
- users select a specific Field from the directory to enter Setup or Policy
- field-specific pages include a visible backlink/CTA to return to `/ui/fields`

## UI Design

### Field Directory page layout

The page should match the existing control-plane style:

- same `base.html`
- same Tailwind utility approach
- same light enterprise visual language

The page includes:

1. **Header**
   - title: `Danh mục Field`
   - short description of the workspace
   - primary CTA: `+ Tạo Lĩnh vực mới`

2. **Top-line summary**
   - total number of Fields
   - number of active / paused / inactive Fields

3. **Field table or cards**
   - recommended: table for density and scanability
   - columns:
     - Field name
     - status
     - short description
     - sources count
     - slots count
     - readiness summary
     - actions

4. **Per-field actions**
   - `Thiết lập` → `/ui/fields/{id}/setup`
   - `Policy` → `/ui/fields/{id}/policy`
   - `Xuất bản` → `/ui/publishes`

### Publish action semantics

The Publish Workspace remains grouped globally by Field.

Therefore, the `Xuất bản` action from the Field Directory should:

- navigate to `/ui/publishes`
- optionally include a query parameter like `?field_id={id}` only if already supported in this batch
- otherwise, a plain link to `/ui/publishes` is acceptable for this batch

To keep scope tight, this batch will treat the Publish action as a navigation affordance to the existing Publish Workspace, not a new field-scoped publish page.

### Backlinks from field-specific pages

To reduce disorientation, both of these pages should include a visible backlink near the title/header:

- `/ui/fields/{id}/setup`
- `/ui/fields/{id}/policy`

Recommended label:

- `← Quay lại Danh mục Field`

## Data Requirements

The Field Directory page must fetch enough data to make the list useful without requiring users to click into each Field blindly.

Per Field, show:

- `id`
- `name`
- `description`
- `status` (`active` / `paused` / `inactive`)
- source count
- slot count
- readiness summary (at least `Ready` / `Not Ready` and blocker count)

Implementation may reuse existing field setup/readiness services directly rather than internal HTTP calls.

## Backend / UI Architecture

### Router

Add to `src/web/ui_router.py`:

- `GET /ui/fields`

This route:

- loads all Fields from the database
- enriches them with counts and readiness summary
- renders `fields/index.html`

### Templates

Add:

- `src/web/templates/fields/index.html`
- optionally `src/web/templates/partials/fields/directory_table.html` if decomposition is helpful

Update:

- `src/web/templates/base.html`
- `src/web/templates/ops/dashboard.html`
- `src/web/templates/fields/setup.html`
- `src/web/templates/policy/workspace.html`

### Link behavior

- no custom JS
- plain server-rendered links are sufficient for this batch
- HTMX is not required for the directory itself unless a later enhancement needs live refresh

## Testing Strategy

Add UI tests covering:

1. `/ui/fields` renders successfully
2. Field list shows seeded Fields
3. page contains links to:
   - `/ui/fields/{id}/setup`
   - `/ui/fields/{id}/policy`
   - `/ui/fields/new`
4. sidebar items for Setup / Policy now point to `/ui/fields` when no active field context is available
5. setup page contains backlink to `/ui/fields`
6. policy page contains backlink to `/ui/fields`

Full regression must still pass after the navigation changes.

## Success Criteria

This batch is successful when:

- users no longer need to manually edit `field_id` in URLs
- there is a clear Field management hub at `/ui/fields`
- Create → Setup → Policy → Publish becomes discoverable and navigable
- Field-specific pages provide a clear return path to the directory
- UI tests and full regression remain green
