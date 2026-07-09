# UI Phase 4 Policy Engine Workspace Design

Date: 2026-04-09

## Purpose

Define the UI design for Module D: the Policy Engine Workspace at `/ui/fields/{id}/policy`.

This phase completes the final core workspace in the control-plane UI by giving managers a browser-based interface to create, inspect, edit, and delete policy rules without touching YAML.

## Approved Scope

Phase 4 includes a manager-facing policy workspace with the following capabilities:

- render a field-specific policy workspace at `/ui/fields/{id}/policy`
- show a top-level `Policy Snapshot` / summary panel
- show three rule management sections:
  - `Content Filters`
  - `Priority Rules`
  - `Editorial Rules`
- support `create` for all three rule groups using inline HTMX forms
- support `edit inline` for all three rule groups using HTMX outerHTML replacement
- support `cancel edit` for all three rule groups
- support `delete` for all three rule groups
- refresh the policy snapshot using `hx-swap-oob` after create/update/delete when summary state may change

## Deliberate Non-Goals

This phase does not include:

- YAML import/export UI
- compiled prompt preview UI
- rule testing playground UI
- search, filter, pagination, or bulk actions
- modal/drawer-based editing

## UI/UX Direction

This workspace must follow the same B2B SaaS / control-plane language established in earlier phases:

- light neutral palette
- compact, data-dense layout
- inline editing rather than modal/drawer flows
- sectioned management surfaces with reusable Jinja partials
- HTMX-driven interactions with no custom frontend framework

Because policy rule management is inherently iterative prompt engineering, edit-in-place is required for a usable operator experience. Users must be able to tune instruction text and example lists quickly without delete-and-recreate workflows.

## Route Structure

### Full page

- `GET /ui/fields/{field_id}/policy`

### Read-only fragments / inline forms

- `GET /ui/partials/fields/{field_id}/policy/content-filters/new`
- `GET /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}`
- `GET /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}/edit`

- `GET /ui/partials/fields/{field_id}/policy/priority-rules/new`
- `GET /ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}`
- `GET /ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}/edit`

- `GET /ui/partials/fields/{field_id}/policy/editorial-rules/new`
- `GET /ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}`
- `GET /ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}/edit`

### HTML mutation wrapper routes

- `POST /ui/partials/fields/{field_id}/policy/content-filters`
- `PATCH /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}`
- `DELETE /ui/partials/fields/{field_id}/policy/content-filters/{rule_id}`

- `POST /ui/partials/fields/{field_id}/policy/priority-rules`
- `PATCH /ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}`
- `DELETE /ui/partials/fields/{field_id}/policy/priority-rules/{rule_id}`

- `POST /ui/partials/fields/{field_id}/policy/editorial-rules`
- `PATCH /ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}`
- `DELETE /ui/partials/fields/{field_id}/policy/editorial-rules/{rule_id}`

These UI wrapper routes will reuse existing backend/domain services rather than making internal HTTP requests.

## Page Structure

The page should extend `base.html` and contain:

1. **Workspace header**
   - field name
   - short explanation of policy control purpose
   - compact product-style status chip

2. **Policy Snapshot panel**
   - active content filter count
   - active priority rule count
   - active editorial rule count
   - missing groups
   - hard-block presence
   - example coverage warning(s)

3. **Content Filters section**
   - read-only list/card/table of rules
   - `+ Thêm Rule` button
   - inline create form region
   - inline edit replacement per row/card

4. **Priority Rules section**
   - same interaction pattern as above

5. **Editorial Rules section**
   - same interaction pattern as above

## Interaction Model

### Create inline

For each section:

- user clicks `+ Thêm Rule`
- HTMX loads the create form into a dedicated inline form region under the section
- submit returns:
  - refreshed rule section via OOB swap or direct replacement
  - reset/empty form region
  - OOB refresh for the policy snapshot panel

### Edit inline

For each rule group, the edit cycle is identical:

#### State 1 — Read-only

Each rule is shown as a static row/card with at least:

- rule name
- enabled/disabled badge
- order / severity where applicable
- instruction preview
- examples preview for content filters
- `Sửa`
- `Xóa`

#### State 2 — Open form

- clicking `Sửa` uses `hx-get`
- target is the current row/card itself
- swap mode is `outerHTML`
- returned HTML is the edit form prefilled with existing values

#### State 3 — Save

- clicking `Lưu` uses `hx-patch`
- server returns:
  - updated read-only row/card replacing the form in-place
  - OOB refresh of the policy snapshot panel

#### State 4 — Cancel

- clicking `Hủy` uses `hx-get` for the read-only fragment
- swap mode is `outerHTML`
- no mutation occurs

### Delete

- clicking `Xóa` uses `hx-delete`
- target is the current row/card
- swap mode should remove the row/card immediately
- response also includes OOB refresh for the policy snapshot panel

## Template Architecture

New templates should live under `src/web/templates/policy/` and `src/web/templates/partials/policy/`.

Expected structure:

- `src/web/templates/policy/workspace.html`
- `src/web/templates/partials/policy/snapshot.html`
- `src/web/templates/partials/policy/content_filters_section.html`
- `src/web/templates/partials/policy/content_filter_row.html`
- `src/web/templates/partials/policy/content_filter_form.html`
- `src/web/templates/partials/policy/content_filter_form_empty.html`
- `src/web/templates/partials/policy/priority_rules_section.html`
- `src/web/templates/partials/policy/priority_rule_row.html`
- `src/web/templates/partials/policy/priority_rule_form.html`
- `src/web/templates/partials/policy/priority_rule_form_empty.html`
- `src/web/templates/partials/policy/editorial_rules_section.html`
- `src/web/templates/partials/policy/editorial_rule_row.html`
- `src/web/templates/partials/policy/editorial_rule_form.html`
- `src/web/templates/partials/policy/editorial_rule_form_empty.html`

## Data Mapping

The workspace should reuse existing policy domain structures from the backend:

- `get_policy_workspace(...)`
- `create_content_filter_rule(...)`
- `update_content_filter_rule(...)`
- `delete_content_filter_rule(...)`
- `create_priority_rule(...)`
- `update_priority_rule(...)`
- `delete_priority_rule(...)`
- `create_editorial_rule(...)`
- `update_editorial_rule(...)`
- `delete_editorial_rule(...)`

UI wrappers are expected to translate HTMX form-urlencoded bodies into the correct Pydantic payloads.

## Validation and Error Handling

The inline forms must support server-side validation feedback.

If a create or edit action fails validation:

- do not crash
- do not return JSON to the browser UI path
- re-render the same inline form with visible errors and the submitted values preserved

If the field or rule no longer exists:

- preserve the correct HTTP 404 for stale-state cases rather than swallowing it into a fake success response

## Testing Expectations

Add focused UI tests for:

- `/ui/fields/{id}/policy` page shell
- rendering of each rule section from seeded data
- create-form partial rendering for each section
- edit-form partial rendering for each section
- create mutation returns HTML with `hx-swap-oob` snapshot refresh
- edit mutation returns updated read-only row/card plus snapshot OOB refresh
- delete mutation supports row/card removal plus snapshot OOB refresh
- invalid form input re-renders the form instead of causing 500
- stale field/rule ids preserve 404 where appropriate

## Done Criteria

Phase 4 is complete when:

- the full policy workspace page renders from real backend data
- all three rule groups support create/edit/cancel/delete inline
- policy snapshot updates after mutations using OOB swaps
- implementation stays within Jinja2 + Tailwind + HTMX constraints
- focused UI tests pass
- full regression remains green
- repo hygiene cleanup is performed at phase end
