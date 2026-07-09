# UI Phase 5 Publish Workspace Implementation Plan

Date: 2026-04-09

## Objective

Implement the final Publish Workspace module at `/ui/publishes` with field-grouped approved articles and an HTMX-driven field publish action.

## Tasks

1. Extend `src/web/ui_router.py`
   - add publish workspace context helper
   - add `/ui/publishes`
   - add `/ui/partials/publishes/{field_id}/run`
   - wire nav so Publish Workspace points to `/ui/publishes`

2. Create publish templates
   - full page workspace
   - grouped list section
   - per-field group partial
   - feedback partial

3. Add UI tests
   - grouped rendering
   - HTMX button wiring
   - publish-run wrapper behavior
   - empty state behavior

4. Verification
   - run focused Phase 5 tests
   - run full pytest

5. Repo hygiene cleanup
   - remove repo-local `__pycache__`
   - rerun focused Phase 5 tests after cleanup
