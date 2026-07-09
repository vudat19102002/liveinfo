# UI Vietnamese Localization Design

Date: 2026-04-11

## Goal

Việt hoá toàn bộ giao diện UI manager-facing của LiveInfo trong `src/web/templates/` và các thư mục con mà không làm thay đổi bất kỳ logic render, HTMX wiring, hay cấu trúc template nào.

## Scope

Applies to all `.html` templates under:

- `src/web/templates/`
- `src/web/templates/fields/`
- `src/web/templates/ops/`
- `src/web/templates/policy/`
- `src/web/templates/publishes/`
- `src/web/templates/reviews/`
- `src/web/templates/partials/**`

## Hard Constraints

1. Do not change:
   - HTML structure
   - Tailwind classes
   - element IDs
   - HTMX attributes
   - Jinja syntax
   - variable names
2. Only change visible text content, including:
   - headings
   - descriptions
   - button labels
   - labels
   - placeholders
   - table headers
   - empty states
   - static status/helper text
3. Preserve core B2B/control-plane terminology where requested:
   - `Field`
   - `Policy`, `Rule`
   - `Content Filters`, `Priority Rules`, `Editorial Rules`
   - `LLM`, `Prompt`, `XML`, `API`
   - states such as `Pending Review`, `Approved`, `Published`, `Ready`, `Hard Block`
4. Use concise, professional Vietnamese appropriate for B2B SaaS software.

## Translation Style

- Prefer Vietnamese-first labels for end-user clarity.
- Keep specialist English terms when they are part of the control-plane domain language.
- Use parenthetical English only when it improves operator clarity, especially for statuses.

Examples:

- `Pending Review` -> `Chờ duyệt (Pending Review)`
- `Approved` -> `Đã duyệt`
- `Published` -> `Đã xuất bản`
- `Ready` -> `Sẵn sàng (Ready)`
- `Add Source` -> `Thêm Nguồn`
- `No pending articles right now.` -> `Hiện không có bài viết nào chờ duyệt.`

## Implementation Notes

- This is a content-only localization pass.
- No router, Python, schema, or test logic should change unless a test expectation explicitly depends on rendered copy.
- If any UI tests assert exact English strings, update only the expected text to the new Vietnamese copy.

## Verification

Minimum verification after localization:

- targeted UI tests for all UI modules
- full `pytest -q`
- quick repo hygiene check to ensure no template drift or stray files were introduced
