# UI Phase 1 Ops Dashboard Design

**Goal:** Build the first manager-facing web UI slice for LiveInfo using Jinja2, TailwindCSS, and HTMX: a shared base layout with navigation for five workspaces, plus the Ops Dashboard page.

**Architecture:** Add a dedicated server-rendered UI router under `/ui/...` that returns Jinja2 templates. Use a shared `base.html` layout for navigation and consistent enterprise styling. Render the Ops Dashboard as a full page at `/ui/ops`, and load/refresh its data blocks through HTMX partial endpoints so each dashboard section can update independently without custom frontend JavaScript.

**Tech Stack:** FastAPI, Jinja2, TailwindCSS via CDN, HTMX, Python 3.11+

---

## Scope

Phase 1 includes only:

- a reusable UI layout
- navigation covering the five planned workspaces
- the Ops Dashboard page
- four dashboard blocks:
  - System Health
  - Top-line Metrics
  - Queue Overview
  - Cost Summary
- HTMX partial endpoints for those blocks

Phase 1 does not include:

- complete UI implementation for Reviews, Field Setup, Policy Engine, or Publish Workspace
- authentication/authorization
- client-side charting
- custom CSS files
- custom JavaScript beyond HTMX usage

## UI Route Structure

The first UI routes will live under `/ui/...`.

Required routes:

- `GET /ui/`
  - landing route for the UI surface
  - may redirect to `/ui/ops`
- `GET /ui/ops`
  - render the full Ops Dashboard page
- `GET /ui/partials/ops/health`
  - render only the System Health block
- `GET /ui/partials/ops/top-metrics`
  - render only the Top-line Metrics block
- `GET /ui/partials/ops/queue-overview`
  - render only the Queue Overview block
- `GET /ui/partials/ops/cost-summary`
  - render only the Cost Summary block

## Template Structure

Templates should be introduced under a proper application template directory rather than under `tests/`.

Recommended structure:

- `src/web/templates/base.html`
  - shared layout shell
- `src/web/templates/ops/dashboard.html`
  - full Ops Dashboard page
- `src/web/templates/partials/ops/health.html`
- `src/web/templates/partials/ops/top_metrics.html`
- `src/web/templates/partials/ops/queue_overview.html`
- `src/web/templates/partials/ops/cost_summary.html`

## Layout Design

The layout should reflect the existing UI design guideline:

- light enterprise control-plane aesthetic
- neutral palette (`bg-gray-50`, `bg-white`, `border-gray-200`)
- compact text sizing (`text-sm` by default)
- strong contrast and readable tables/cards

The base layout must include navigation links for all five workspaces:

- Ops Dashboard
- Moderation Queue
- Field Setup
- Policy Engine
- Publish Workspace

Only Ops Dashboard will be implemented in Phase 1, but the other four items must be visible in the layout so the product direction is established.

## Ops Dashboard Composition

### 1. System Health

Purpose:

- give operators an at-a-glance signal that the system is up and the service layer is reachable

Phase 1 requirement:

- display a compact status block populated from backend data already available through ops APIs
- use semantic badges/colors that match the guideline

### 2. Top-line Metrics

Purpose:

- summarize the control-plane state in one row of compact cards

Expected content:

- total fields
- active fields
- paused fields
- pending review
- approved
- published

If the `/ops/dashboard` payload differs, the UI should map to the closest available aggregate fields without inventing unsupported data.

### 3. Queue Overview

Purpose:

- show field-by-field queue status in a dense, readable table

Expected content:

- field name
- pending review count
- approved count
- published count
- rejected count

### 4. Cost Summary

Purpose:

- make model/token/cost visibility available directly on the landing dashboard

Expected content:

- total events
- total input tokens
- total output tokens
- estimated cost
- optional compact breakdown if already available in the ops payload or through related ops APIs

## Data Strategy

The user's requirement explicitly says the Ops Dashboard should display data from `API /ops/dashboard`.

Design rule:

- the full dashboard page should be grounded in `/ops/dashboard`
- if `/ops/dashboard` alone does not provide enough shape for the Queue Overview or Cost Summary block, the implementation may internally combine existing ops service calls already present in the backend, but the page must remain an Ops Dashboard backed by real ops data rather than mocked values
- no fake numbers and no placeholder metrics

## HTMX Behavior

Each dashboard block should support independent refresh.

Recommended pattern:

- page shell loads fast
- each block contains HTMX attributes such as:
  - `hx-get`
  - `hx-trigger="load"`
  - optional periodic refresh like `every 30s`
  - `hx-target="this"`
  - `hx-swap="outerHTML"`

This keeps the UI simple and avoids custom JavaScript.

## FastAPI Integration

A dedicated UI router should be added under `src/web/ui_router.py` and mounted in `src/main.py`.

The router should:

- configure Jinja2 templates
- render full pages for `/ui/...`
- render partial templates for HTMX fragment routes

## Testing Strategy

Add route-level tests for the new UI endpoints.

Minimum expectations:

- `/ui/` returns a redirect or a successful page response
- `/ui/ops` returns `200`
- all Ops partial endpoints return `200`
- rendered HTML includes:
  - menu items for the five workspaces
  - the Ops Dashboard title
  - identifiable block containers for the four dashboard sections

Phase 1 does not require browser snapshot testing.

## Success Criteria

Phase 1 is complete when:

- a manager can open `/ui/ops`
- the page renders using Jinja2 and Tailwind
- the shared layout contains the five workspace navigation items
- the four Ops Dashboard blocks render real backend data
- HTMX partial endpoints work independently
- route-level UI tests pass
