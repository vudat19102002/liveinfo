# UI Guided Progression Refactor Implementation Plan

Date: 2026-04-12
Spec: `docs/superpowers/specs/2026-04-12-ui-guided-progression-refactor-design.md`

## Objective

Refactor the current manager-facing UI toward a clearer guided progression model by updating only templates and corresponding UI tests.

## Scope

In scope:

- make Publish empty state actionable
- simplify Setup by removing duplicated Policy summary
- turn the readiness panel into a clearer activation checklist
- clean up manager-facing terminology in touched templates
- improve visual hierarchy of actions in the Field Directory

Out of scope:

- any database changes
- any business-rule or API changes
- new workflows or new backend endpoints
- search/filter/wizard/onboarding systems

## Steps

### 1. Update failing tests first

Adjust/add UI tests so they expect the new UX behavior:

- publish empty state shows CTA to `/ui/reviews`
- setup page no longer renders `Tổng quan Policy`
- setup page contains bottom CTA to Policy
- readiness panel renders new wording:
  - `Điều kiện Kích hoạt`
  - `Điều kiện bắt buộc`
  - `Cảnh báo`
  - `Khuyến nghị tối ưu`
- field directory action hierarchy still exposes Setup/Policy/Publish links, with Setup remaining primary

Likely tests affected:

- `tests/test_ui_field_setup_workspace.py`
- `tests/test_ui_publishes_workspace.py`
- `tests/test_ui_field_directory.py`
- potentially `tests/test_ui_ops_dashboard.py` if terminology drift touches existing assertions

### 2. Refactor Publish empty state

Update:

- `src/web/templates/partials/publishes/groups_section.html`

Changes:

- replace passive empty-state copy
- add CTA button/link to `/ui/reviews`

### 3. Refactor Setup workspace

Update:

- `src/web/templates/fields/setup.html`

Changes:

- remove `Tổng quan Policy` block entirely
- add bottom navigation block linking to `/ui/fields/{{ field.id }}/policy`
- ensure resulting layout still feels balanced after removal

### 4. Refactor readiness panel wording and presentation

Update:

- `src/web/templates/partials/fields/readiness_panel.html`

Changes:

- rename the panel to `Điều kiện Kích hoạt`
- present required conditions in a checklist-like structure
- rename supporting sections to:
  - `Điều kiện bắt buộc`
  - `Cảnh báo`
  - `Khuyến nghị tối ưu`
- make the missing-source row visibly actionable via anchor toward the Sources section

### 5. Refactor Field Directory action hierarchy

Update:

- `src/web/templates/fields/index.html`

Changes:

- `Thiết lập` becomes the dominant primary action
- `Policy` and `Xuất bản` become quieter secondary actions

### 6. Terminology cleanup in touched templates

While editing the scoped templates, normalize the agreed terms:

- `Policy Engine Workspace` → `Không gian Cấu hình AI`
- `Top N / Chu kỳ` → `Số lượng bài thu thập mỗi chu kỳ`
- and the readiness-related terminology listed in the spec

### 7. Verification

Run at minimum:

- focused UI test slice for the touched workspaces
- `ruff` on changed test files
- full `pytest -q`

### 8. Repo hygiene cleanup

At the end:

- remove repo-local `__pycache__`
- re-run the focused UI test slice
- ensure no stale files were introduced

### 9. Review handoff

Write a review handoff summarizing:

- UX goals of the batch
- templates changed
- visible behavior changes
- verification evidence
- remaining open UX questions, if any

## Expected Files

Likely files to change:

- `src/web/templates/partials/publishes/groups_section.html`
- `src/web/templates/fields/setup.html`
- `src/web/templates/partials/fields/readiness_panel.html`
- `src/web/templates/fields/index.html`
- `tests/test_ui_publishes_workspace.py`
- `tests/test_ui_field_setup_workspace.py`
- `tests/test_ui_field_directory.py`
- `docs/2026-04-12-ui-guided-progression-review-handoff.md`

## Definition of Done

This batch is done when:

- publish empty state tells users what to do next
- setup page is less cognitively overloaded
- readiness panel reads like an activation checklist
- field directory actions show clear visual hierarchy
- touched UI tests and full regression pass
- review handoff is written and ready to send
