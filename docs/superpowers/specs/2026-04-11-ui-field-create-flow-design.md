# UI Field Create Flow Design

Date: 2026-04-11

## Goal

Add a manager-facing web flow for creating a new Field from the UI, then redirecting the operator directly into the new Field Setup workspace.

## Scope

This feature adds:

- `GET /ui/fields/new`
- `POST /ui/fields/new`
- `src/web/templates/fields/new.html`
- a dashboard CTA linking to `/ui/fields/new`

## Workflow

1. operator opens `/ui/fields/new`
2. operator fills `Tên Lĩnh vực` and optional `Mô tả chi tiết`
3. form submits via HTMX using `hx-post` and `hx-swap="none"`
4. backend validates input and creates a `Package`
5. backend returns `303` redirect plus `HX-Redirect`
6. browser lands on `/ui/fields/{id}/setup`

## Constraints

- no custom JavaScript
- keep the current FastAPI + Jinja2 + Tailwind + HTMX pattern
- use a UI wrapper route in `src/web/ui_router.py`
- validation failure must re-render the same form with Vietnamese error text
- successful creation must set both `Location` and `HX-Redirect`

## Data Rules

A new `Package` is created with:

- `name`
- `description`
- `is_active=False`
- `is_paused=False`

If `name` is empty after trimming, creation is rejected and the form re-renders with:

- `Tên lĩnh vực không được để trống`

## UI Requirements

- form is Vietnamese-first
- dashboard gets a prominent CTA: `+ Tạo Lĩnh vực mới`
- cancel action returns to `/ui/ops`

## Verification

Minimum verification:

- page render test for `/ui/fields/new`
- validation re-render test for empty name
- successful create test for DB persistence + redirect headers
- focused UI suite + full `pytest -q`
