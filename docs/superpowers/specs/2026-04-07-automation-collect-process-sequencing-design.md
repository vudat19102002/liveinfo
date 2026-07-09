# Automation Collect-Process Sequencing Design

Date: 2026-04-07

## Context

In runtime automation mode, `celery-beat` currently schedules these tasks on the same cadence:

- `collectors.collect_all_active_packages`
- `processors.process_all_ready_packages`
- `publishers.publish_approved`

The Hướng B runtime test exposed a sequencing flaw:

- collect now correctly reads manager-facing `field_sources`
- collect fetched real RSS data for field `40`
- process ran in the same scheduler burst, but before the new raw articles were available
- result: collect succeeded, process reported `packages: 0`, and the newly collected batch waited for a later cycle

This is not incidental noise. It is a real orchestration problem in automation mode.

## Goal

Make automation mode deterministic enough that one scheduler cycle can:

1. collect new raw articles
2. immediately process packages that actually received new raw articles
3. keep publish as a separate scheduled concern

The fix must preserve manual manager-facing actions and legacy runtime compatibility.

## Non-Goals

- Replacing manual ops actions such as `POST /ops/fields/{id}/process`
- Removing `processors.process_package` or `processors.process_all_ready_packages`
- Reworking publish scheduling in this batch
- Expanding source resolver support beyond the currently supported manager-facing RSS mapping

## Options Considered

### Option 1: Orchestrated collect -> process task

Add a new automation task that performs a full scheduler cycle in order:

1. collect active packages
2. identify packages that received new raw articles
3. process only those packages

Recommendation: **choose this**

Why:

- fixes the root cause instead of relying on timing luck
- keeps orchestration logic in one explicit place
- reduces wasted processing by targeting only packages with new raw
- remains easy to observe in logs and runtime ops

### Option 2: Offset beat timings

Keep separate tasks, but move process later than collect.

Rejected because:

- still timing-based and fragile
- breaks down if collect is slower than expected
- does not guarantee same-cycle behavior

### Option 3: Collector enqueues process per package

After collect for a package succeeds, enqueue `processors.process_package(package_id)`.

Rejected for this batch because:

- works, but pushes orchestration into collector task flow
- makes responsibilities less explicit than a dedicated automation task

## Chosen Design

### New automation task

Add a new Celery task:

- `automation.collect_and_process_active_packages`

This task becomes the main beat entry for the collect/process cycle.

### Runtime flow

One automation cycle will:

1. load all active, non-paused packages
2. collect for each package
3. track which packages produced newly inserted raw articles
4. process only those packages
5. return a combined result summary

High-level result shape:

- `packages_checked`
- `packages_with_new_raw`
- `collected`
- `processed_packages`
- `processed`
- `saved`
- `rejected`
- `skipped`

### Collector contract change

The aggregate collect path needs to expose enough data for orchestration.

Instead of only returning total collected count, the internal collector aggregate will also surface:

- per-package collected counts
- package ids whose cycle inserted at least one new raw article

This can be done through an internal result structure while preserving the existing public task shape where needed.

### Beat schedule change

Replace this beat entry:

- `process-all-ready-packages`

with:

- `collect-and-process-active-packages`

Beat will then schedule:

- `automation.collect_and_process_active_packages` every 30 minutes
- `publishers.publish_approved` every 60 minutes

This keeps publish independent while making collect/process deterministic.

### Backward compatibility

The following remain available and unchanged for manual or targeted operations:

- `collectors.collect_package`
- `collectors.collect_all_active_packages`
- `processors.process_package`
- `processors.process_all_ready_packages`
- ops manual triggers for process/publish

The new orchestration is for scheduled automation mode, not a removal of existing task interfaces.

## Data Flow

### Scheduled automation mode

1. `celery-beat` triggers `automation.collect_and_process_active_packages`
2. task loads active packages
3. collector fetches raw content using runtime source resolution
4. orchestration records package ids with newly inserted raw rows
5. processor runs only for those package ids
6. pending/rejected records are created
7. later publish cycle handles approved records as usual

### Manual mode

Manual ops and review/publish flows stay unchanged.

## Error Handling

- if collect fails for one package, the cycle should continue with other packages
- if process fails for one package, that failure should be isolated and reported without collapsing the whole cycle
- unsupported manager-facing field sources continue to be skipped safely by the resolver
- no package should be processed just because it is active; it must have newly collected raw data in that cycle

## Observability

The new automation task should log enough context to support runtime verification:

- number of active packages checked
- package ids collected successfully
- package ids skipped because no new raw data was inserted
- package ids processed

This does not require a large new observability system; only structured logging clarity for the cycle.

## Testing Strategy

Add focused tests for the automation orchestration:

1. collect inserts new raw for one package -> same cycle processes that package
2. collect inserts no new raw -> processing is skipped
3. multiple packages active -> only packages with new raw are processed
4. legacy/manual tasks still work independently
5. beat configuration points to the new automation task instead of separate process scheduling

Runtime re-verification after implementation:

1. rebuild app/worker/beat
2. keep only field `40` active for the test
3. run automation mode with real RSS source
4. verify in one cycle:
   - collect occurs
   - processing follows in the same cycle
   - costs or review/reject counts change accordingly

## Risks

- if the internal collect contract changes too broadly, legacy callers could be affected
- if orchestration swallows package-level failures, runtime debugging gets harder
- if processing is still allowed to scan all active packages inside the orchestration path, cost savings are lost

The implementation should therefore keep orchestration explicit and package-targeted.

## Definition of Done

This batch is done when:

- scheduled automation no longer relies on collect/process racing in the same beat burst
- one automation cycle can collect and then process newly collected raw data for the same package
- manager-facing manual workflows remain unchanged
- tests cover the new orchestration behavior
- Hướng B runtime test advances past collect and into actual processing on real phong thủy/tử vi data
