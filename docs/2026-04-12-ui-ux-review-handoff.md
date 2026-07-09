# UI UX Review Handoff

Date: 2026-04-12

## Review Scope

This handoff is for a focused **UI/UX architecture review** of the current LiveInfo web control plane.

The backend and primary UI modules are implemented and passing tests, but real-user testing uncovered several UX gaps and workflow frictions that now need design-level review.

Please review the current UI/UX as a product surface, not only as a code artifact.

## Current Product Surface

The system currently has the following manager-facing modules:

- `A. Ops Dashboard` → `/ui/ops`
- `B. Moderation Queue` → `/ui/reviews`
- `C. Field Setup Workspace` → `/ui/fields/{id}/setup`
- `D. Policy Engine Workspace` → `/ui/fields/{id}/policy`
- `E. Publish Workspace` → `/ui/publishes`
- `Field Create Flow` → `/ui/fields/new`
- `Field Directory` → `/ui/fields`

## Verified Technical Status

The implementation is technically healthy at the moment:

- UI flow for `Create Field` works with HTMX redirect
- validation errors now render correctly inside the create form
- a new `Field Directory` hub exists at `/ui/fields`
- users no longer need to hand-edit `field_id` in URLs to reach Setup / Policy
- focused navigation/UI tests are passing
- full regression is passing

Latest verification evidence:

- focused navigation/UI slice: `27 passed, 1 warning`
- full suite: `232 passed, 1 warning`
- `ruff` checks pass on changed UI Python/test files

## Why This Review Is Needed

During manual testing, the system was technically functional but still confusing from a manager/operator perspective.

The gap is no longer "does it render" or "does it pass tests".

The gap is now:

- does the control plane feel understandable?
- can a manager naturally discover the next step?
- does each workspace clearly communicate where the user is and what to do next?
- do the pages feel connected into a coherent workflow?

## Real UX Findings From Manual Testing

These findings came from actual hands-on usage.

### 1. Field navigation was previously too implicit

Before the new directory page, the user had to manually edit URLs such as:

- `/ui/fields/{id}/setup`
- `/ui/fields/{id}/policy`

This was recognized as unacceptable for a B2B control plane.

A first fix has now been implemented via `/ui/fields`, but the overall navigational clarity still needs architecture review.

### 2. The user can still feel lost after landing inside a Field

Even with Setup and Policy working, the user reported that after using the system they were still "not really understanding anything" operationally.

This suggests the product has a **comprehension problem**, not just a routing problem.

Possible causes:

- too much dense information without a clear recommended next step
- status labels and workspace labels may still be too implementation-oriented
- insufficient guidance on what a manager should do first, second, and third
- pages may be internally correct but externally disconnected as a journey

### 3. Setup page is information-rich but may be cognitively heavy

The Setup page currently mixes:

- Field overview
- readiness panel
- policy summary
- sources table
- schedule slots table

This is powerful, but may overload users who just created a Field and want to know:

- what is missing?
- what should I do next?
- which action is highest priority?

### 4. Policy page is powerful but may feel detached from activation flow

The Policy page exposes:

- Content Filters
- Priority Rules
- Editorial Rules
- snapshot summary

But a non-technical operator may not understand:

- why they are here now
- whether this page is optional or mandatory
- what minimum configuration is needed before the Field is actually usable

### 5. Publish workspace is clear when data exists, but empty-state experience matters more than expected

When the publish queue is empty, the workspace currently communicates that there is nothing to publish.

That is technically correct, but it may leave users without guidance such as:

- do I need to approve articles first?
- which workspace should I go to next?
- why is publish empty right now?

### 6. Create Field flow is now technically correct, but operational onboarding remains thin

The create flow now works:

- create field
- redirect to setup
- validation is rendered correctly

However, the user still needs stronger product guidance after creation.

The redirect lands them in Setup, but the page may not yet answer the practical question:

- "What exactly should I do next to make this Field go live?"

## What Has Already Been Improved

These UX-related fixes have already been applied:

### Navigation improvements

- added `Field Directory` at `/ui/fields`
- added direct links per field to:
  - Setup
  - Policy
  - Publish workspace
- added backlinks from:
  - Setup
  - Policy
- added Ops CTA to the Field Directory

### Form behavior improvements

- removed browser-native validation popups in English from the create form
- moved validation messaging into the product UI in Vietnamese
- fixed the HTMX error-render path so validation errors actually display

## Active Files Relevant To This Review

Backend/UI wiring:

- `src/web/ui_router.py`
- `src/main.py`

Navigation / layout templates:

- `src/web/templates/base.html`
- `src/web/templates/ops/dashboard.html`
- `src/web/templates/fields/index.html`
- `src/web/templates/fields/new.html`
- `src/web/templates/fields/setup.html`
- `src/web/templates/policy/workspace.html`
- `src/web/templates/publishes/workspace.html`

Related partials likely relevant to UX review:

- `src/web/templates/partials/fields/readiness_panel.html`
- `src/web/templates/partials/fields/sources_table.html`
- `src/web/templates/partials/fields/slots_table.html`
- `src/web/templates/partials/policy/snapshot.html`
- `src/web/templates/partials/publishes/groups_section.html`

Tests:

- `tests/test_ui_field_directory.py`
- `tests/test_ui_field_setup_workspace.py`
- `tests/test_ui_policy_workspace.py`
- `tests/test_ui_ops_dashboard.py`
- `tests/test_ui_publishes_workspace.py`

## Review Questions For The Architect

Please review specifically for these UX/product questions:

1. **Field Journey**
   - Is the manager journey now clear enough from Create → Setup → Policy → Review → Publish?
   - If not, where is the main break in comprehension?

2. **Field Directory**
   - Is `/ui/fields` the right central hub?
   - Is the information density there correct, or should it be simplified / expanded?

3. **Setup Workspace**
   - Is the Setup page currently too heavy for first-time use?
   - Should the readiness area more aggressively guide the user toward the next required action?

4. **Policy Workspace**
   - Does the Policy page clearly communicate minimum viable configuration?
   - Should it more explicitly explain how policy quality affects readiness / activation?

5. **Publish Workspace**
   - Is the empty state good enough?
   - Should it contain stronger directional guidance back to Review or Field Setup?

6. **Terminology / Orientation**
   - Are current section titles and badge labels understandable for managers?
   - Which labels feel too technical or too implementation-centric?

7. **Control Plane Coherence**
   - Does the system feel like one coherent application, or like several correct pages loosely stitched together?

## Suggested Architectural Focus

If the architect agrees, the next improvement phase should likely focus on **workflow clarity and guided progression**, not just more CRUD features.

Potential follow-up directions may include:

- stronger step-by-step guidance on Field Setup pages
- explicit progress model for "what remains before go-live"
- better empty-state routing between modules
- clearer cross-links between Setup, Policy, Review, and Publish
- improved product copy for operator comprehension

## Current Status

Status: Ready for UI/UX architecture review
