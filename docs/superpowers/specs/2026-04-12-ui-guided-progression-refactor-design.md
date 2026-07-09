# UI Guided Progression Refactor Design

Date: 2026-04-12

## Purpose

This batch refactors the current manager-facing UI toward a stronger **guided progression** model.

The goal is not to add new backend capability, but to improve user flow, comprehension, and action clarity across existing workspaces.

## Scope

This batch changes UI templates only.

No database schema changes.
No business-rule changes.
No backend workflow changes.

Primary target templates:

- `src/web/templates/partials/publishes/groups_section.html`
- `src/web/templates/fields/setup.html`
- `src/web/templates/partials/fields/readiness_panel.html`
- `src/web/templates/fields/index.html`
- any directly-related UI partials needed to keep terminology consistent

## Goals

1. make empty states actionable rather than passive
2. reduce cognitive load in Setup by removing non-essential summary duplication
3. turn the readiness area into a more obvious activation checklist
4. clean up terminology to be more manager-friendly and consistently Vietnamese
5. improve visual hierarchy in the Field Directory actions

## Detailed Changes

### 1. Publish Workspace empty state

In `groups_section.html`:

- replace the current empty-state copy with:
  - `Hiện chưa có bài viết nào đủ điều kiện xuất bản.`
- add a clear CTA below it:
  - `Đến Hàng đợi Duyệt bài →`
  - link target: `/ui/reviews`

This makes the empty state directional instead of dead-ended.

### 2. Setup Workspace simplification

In `setup.html`:

- remove the entire `Tổng quan Policy` block from the Setup page
- keep Setup focused on:
  - field overview
  - activation conditions/readiness
  - sources
  - schedule slots
- add a bottom navigation block linking to the Policy workspace:
  - `Tiếp theo: Cấu hình AI (Policy) →`
  - target: `/ui/fields/{{ field.id }}/policy`

This creates a clearer flow:

- setup sources and slots first
- then move to Policy intentionally

### 3. Readiness panel as activation checklist

In `readiness_panel.html`:

- rename the panel heading from readiness wording to:
  - `Điều kiện Kích hoạt`
- replace blocker-heavy framing with checklist-oriented framing
- visually present required items like a to-do checklist with clear status semantics
  - unmet required items → red / failed state
  - satisfied conditions or positive indicators → green / complete state when available
- rename sections to:
  - `Điều kiện bắt buộc`
  - `Cảnh báo`
  - `Khuyến nghị tối ưu`
- where the missing-source condition appears, make the row actionable by linking or visually directing the user toward the Sources section lower on the page
  - anchor target should point to the sources area in the same workspace

This should feel like a guided activation checklist, not a raw diagnostic dump.

### 4. Terminology cleanup

Across the touched UI templates, standardize these terms:

- `Blocker` → `Điều kiện bắt buộc`
- `Warning` → `Cảnh báo`
- `Suggestion` → `Khuyến nghị tối ưu`
- `Policy Engine Workspace` → `Không gian Cấu hình AI`
- `Top N / Chu kỳ` → `Số lượng bài thu thập mỗi chu kỳ`

The intent is to make the UI sound more like a manager tool and less like an internal engineering dashboard.

### 5. Field Directory action hierarchy

In `fields/index.html`:

- make `Thiết lập` the primary action button visually
- downgrade `Policy` and `Xuất bản` to secondary/quiet actions (link-style or minimal secondary button)

This establishes the intended user progression:

- Setup first
- Policy second
- Publish later

## Non-Goals

This batch does not:

- add new APIs or HTMX mutations
- redesign page information architecture outside the listed changes
- add wizard steps, progress bars, or search/filter features
- add analytics, tooltips, or onboarding overlays

## Testing Strategy

Update existing UI tests only as needed to reflect changed visible text and structural changes.

At minimum verify:

- publish empty state contains the new CTA to `/ui/reviews`
- setup page no longer renders the policy summary block
- setup page includes the bottom CTA to Policy
- readiness panel new headings/labels render
- field directory still renders action links, with `Thiết lập` remaining the dominant CTA

## Success Criteria

This batch is successful when:

- the Publish empty state points users to the next productive action
- the Setup page feels more focused and less overloaded
- the Readiness panel reads like an activation checklist
- terminology is more consistently manager-facing
- Field Directory actions guide users toward the intended next step
