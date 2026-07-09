# UI Guided Progression Review Handoff

Date: 2026-04-12

## Review Scope

This handoff is for the focused UI/UX refactor batch that applies **guided progression** improvements across the current LiveInfo control plane.

This batch changes templates and UX copy only.

No database changes.
No backend workflow changes.
No API contract changes.

## Purpose Of This Batch

The goal was to reduce user confusion and make the control plane feel more guided, especially across:

- Setup
- Policy
- Publish
- Field Directory

This batch responds directly to manual UX review feedback that the system was technically working but still felt cognitively heavy and insufficiently directional.

## Files Changed In Scope

Templates:

- `src/web/templates/partials/publishes/groups_section.html`
- `src/web/templates/fields/setup.html`
- `src/web/templates/partials/fields/readiness_panel.html`
- `src/web/templates/fields/index.html`
- `src/web/templates/policy/workspace.html`

Tests:

- `tests/test_ui_publishes_workspace.py`
- `tests/test_ui_field_setup_workspace.py`
- `tests/test_ui_field_directory.py`
- `tests/test_ui_policy_workspace.py`

Design / plan docs:

- `docs/superpowers/specs/2026-04-12-ui-guided-progression-refactor-design.md`
- `docs/superpowers/plans/2026-04-12-ui-guided-progression-refactor-implementation.md`

## What Was Changed

### 1. Publish empty state now gives a next step

Updated `src/web/templates/partials/publishes/groups_section.html`.

Changes:

- replaced passive empty-state copy
- new empty-state headline:
  - `Hiện chưa có bài viết nào đủ điều kiện xuất bản.`
- added CTA button:
  - `Đến Hàng đợi Duyệt bài →`
  - target: `/ui/reviews`

Effect:

- empty Publish is no longer a dead end
- users are told where to go next when nothing is publishable yet

### 2. Setup page is simplified

Updated `src/web/templates/fields/setup.html`.

Changes:

- removed the entire `Tổng quan Policy` block from Setup
- kept Setup focused on:
  - Field overview
  - activation conditions
  - Sources
  - Schedule slots
- added bottom CTA:
  - `Tiếp theo: Cấu hình AI (Policy) →`
  - target: `/ui/fields/{id}/policy`
- renamed:
  - `Top N / Chu kỳ` → `Số lượng bài thu thập mỗi chu kỳ`

Effect:

- Setup is more focused on operational prerequisites
- users are explicitly guided into the next workspace instead of having to infer the next step

### 3. Readiness panel now behaves like an activation checklist

Updated `src/web/templates/partials/fields/readiness_panel.html`.

Changes:

- renamed panel heading to:
  - `Điều kiện Kích hoạt`
- renamed count/section labels to:
  - `Điều kiện bắt buộc`
  - `Cảnh báo`
  - `Khuyến nghị tối ưu`
- blocker section now renders more like a checklist with status indicators
- zero-blocker state now reads like a completed checklist state instead of a silent absence of errors
- when a missing-source issue appears, the corresponding action hint becomes an actionable anchor toward `#field-sources-section`

Effect:

- the panel feels less like a raw diagnostic dump
- it feels more like an operator to-do list before activation

### 4. Field Directory action hierarchy is clearer

Updated `src/web/templates/fields/index.html`.

Changes:

- `Thiết lập` is now the dominant primary action button
- `Policy` and `Xuất bản` are quieter secondary text actions
- readiness summary wording in the table now uses:
  - `Điều kiện bắt buộc`
  - `Cảnh báo`

Effect:

- users are visually guided toward Setup first
- secondary actions are still available, but no longer compete equally with the intended primary next step

### 5. Policy workspace terminology is cleaner

Updated `src/web/templates/policy/workspace.html`.

Changes:

- title changed from:
  - `Không gian Policy Engine`
- to:
  - `Không gian Cấu hình AI`

Effect:

- terminology is more manager-facing and less engineering-internal

## Verification Evidence

Focused UI regression for this batch:

```bash
.venv/bin/python -m pytest \
  tests/test_ui_publishes_workspace.py \
  tests/test_ui_field_setup_workspace.py \
  tests/test_ui_field_directory.py \
  tests/test_ui_policy_workspace.py -q
```

Result:

- `28 passed, 1 warning`

Lint:

```bash
.venv/bin/ruff check \
  tests/test_ui_publishes_workspace.py \
  tests/test_ui_field_setup_workspace.py \
  tests/test_ui_field_directory.py \
  tests/test_ui_policy_workspace.py
```

Result:

- `All checks passed!`

Full regression:

```bash
.venv/bin/python -m pytest -q
```

Result:

- `232 passed, 1 warning`

Repo hygiene post-check:

- removed repo-local `__pycache__`
- re-ran focused UI suite after cleanup
- focused suite remained green:
  - `28 passed, 1 warning`

## Residual UX Questions For Review

This batch intentionally improves guidance, but does not fully solve every product-level UX concern.

Please review particularly for:

1. whether the Setup page now has the right cognitive load after removing the Policy summary
2. whether the `Điều kiện Kích hoạt` checklist is sufficiently actionable and understandable
3. whether the Publish empty state CTA is enough, or if it still needs stronger cross-workspace guidance
4. whether the Field Directory now establishes the correct default user journey
5. whether additional progression cues are still needed between:
   - Setup
   - Policy
   - Review
   - Publish

## Current Status

Status: Ready for architecture review
