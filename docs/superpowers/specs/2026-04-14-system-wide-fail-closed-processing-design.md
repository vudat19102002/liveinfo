# System-Wide Fail-Closed Processing Design

Date: 2026-04-14

## Goal

Apply a single system rule across the entire LiveInfo pipeline:

- if a stage fails, processing stops at that stage
- the system must surface the failure at that stage
- the system must not fabricate output, silently fall back, or continue with invented data

This policy applies to all modules:

- collectors
- processors
- policies
- reviews
- publishes
- manager-facing web UI

## Root Problem Observed

Manual review of real production-like data showed that `summary` and `edited_content` were being generated even when the AI provider was unavailable or out of credit.

Evidence from the current system:

- `src/processors/clients/claude.py` currently falls back to local snippet-based helpers when Claude fails
- those fallback helpers generate abbreviated text ending with `...`
- Celery logs show `Anthropic API credit balance is too low` followed by:
  - `claude.summarize_fallback`
  - `claude.edit_fallback`
- processed rows still reached `pending_review` despite failed AI generation

This violates the product rule that AI should:

- read the collected article content
- summarize the main content
- produce a 2-3 line summary
- produce editorial content based on the article

The current fallback behavior hides real failures and creates false confidence.

## Product Rule

LiveInfo must run in **fail-closed** mode.

That means:

- do not auto-invent `summary`
- do not auto-invent `edited_content`
- do not silently replace AI output with local fallback snippets
- do not advance an article into the next stage if the current stage failed
- do not mark an item successful when the underlying operation failed

Instead:

- persist the stage-specific failure
- expose a clear status and message in the appropriate workspace
- require the operator to fix the root issue and retry

## Scope

This design covers:

1. collector failure handling
2. processor failure handling
3. policy/check/review gating
4. publish failure handling
5. unified stage-aware status surfacing in UI
6. removal of silent fallback behavior
7. tests that lock the fail-closed rule in place

This design does **not** introduce:

- new database tables unless required
- speculative resilience features
- automatic retry orchestration redesign beyond current Celery retry semantics

## Design Principles

### 1. Stop at the failing stage

Every pipeline stage is a gate.

- if `collect` fails, stop at `collect`
- if `content_filter` fails, stop at `content_filter`
- if `summary` fails, stop at `summary`
- if `edit` fails, stop at `edit`
- if `publish` fails, stop at `publish`

### 2. No fabricated outputs

The system must never create user-facing AI output unless that output truly came from the AI stage that owns it.

Examples that must be removed:

- title + first 220 chars pretending to be an AI summary
- summary reused as editorial content because edit failed
- publish marked successful after only partial channel success without explicit failure accounting

### 3. Surface failure where it occurs

Failure must be visible in the workspace that owns the action.

Examples:

- source fetch error -> Setup / Source-related status
- processor AI summary error -> Review queue / field processing status
- XML rendering error -> Publish workspace field group
- Telegram send error -> Publish workspace channel-specific status

### 4. Operator can trust the state machine

A manager should be able to assume:

- `pending_review` means summary + editorial content were generated successfully
- `approved` means the reviewed article is real and editable
- `published` means the selected publish channels completed successfully

## Required Status Model Changes

### Processed article lifecycle

Current statuses such as:

- `processing`
- `pending_review`
- `approved`
- `rejected`
- `published`

are not enough on their own because they do not clearly represent stage-specific failure.

The system needs stage-aware failure metadata.

### Recommended minimal approach

Keep the existing `status` values for broad lifecycle compatibility, but add stage-failure fields on `ProcessedArticle`:

- `failure_stage: str | None`
- `failure_code: str | None`
- `failure_message: str | None`
- `failed_at: datetime | None`
- `retryable: bool`

`processing_stage` already exists and should continue to indicate the last successful checkpoint.

### Meaning

Examples:

- `status = processing`, `failure_stage = summary`
- `status = processing`, `failure_stage = edit`
- `status = approved`, `failure_stage = None`
- `status = published`, `failure_stage = None`

This preserves compatibility while making failures explicit.

## Source/collector failure visibility

Field/source-level collection problems should be surfaced without inventing raw article success.

Recommended minimal approach:

- keep using `RawArticle.fetch_status` and `normalization_status`
- expose failed or incomplete source collection states in Setup and Field Directory summaries
- do not create downstream processing rows from unusable source payloads

## Publish failure visibility

For publish, failure metadata should be stored at the publish output layer and reflected in UI feedback.

Recommended behavior:

- XML generation failure -> no `published_at` update for affected articles
- Telegram send failure -> no `published_at` update for affected articles if publish is atomic across selected channels
- mixed channel results must be explicit, never hidden inside a success toast

## Module-by-Module Behavior

### A. Collectors

#### Current problem space

Collectors can fetch incomplete source content or fail to fetch the full article body.

#### Required behavior

- if fetch fails, store fetch failure state
- if normalization fails, store normalization failure state
- do not treat a partial/failed source fetch as a valid full-content article unless the source type explicitly allows it
- if the business rule for a field requires full article content, processor must refuse to summarize an article with empty or unusable normalized content

### B. Processor content filters

#### Current behavior

Content filters can fallback to permissive pass behavior if the provider fails.

#### Required behavior

- if content filter evaluation cannot run, do not default to pass
- mark the article as failed at `content_filter`
- do not proceed to relevance scoring, summary, or edit

### C. Processor summary stage

#### Current behavior

`ClaudeClient.summarize()` currently falls back to `_fallback_summary()`.

#### Required behavior

- remove silent fallback summary generation
- if summary generation fails, persist:
  - `failure_stage = summary`
  - error code/message
- do not write any fake `summary`
- do not continue into standards or edit

#### Content requirement

The summary stage must operate on the actual selected article body, not an invented snippet.

If input truncation remains necessary for provider limits, the system must treat that as an explicit product tradeoff rather than pretending the AI read the full article.

For this design, the intended business rule is:

- the system should use the full normalized article content whenever technically possible
- if provider limits force truncation, that truncation must be explicit, configurable, and reviewable
- no fallback-generated summary may be presented as AI output

### D. Processor standards stage

#### Required behavior

- if standards checking fails technically, stop at `standards_check`
- do not convert standards-check failure into pass
- do not continue into edit

### E. Processor editorial stage

#### Current behavior

`ClaudeClient.edit()` currently falls back to `_fallback_edit()`.

#### Required behavior

- remove silent fallback editorial generation
- if edit fails, persist:
  - `failure_stage = edit`
  - error code/message
- do not write fake `edited_content`
- do not finalize article as `pending_review`

### F. Reviews workspace

#### Current product rule

The review queue must only contain articles whose AI pipeline completed successfully.

#### Required behavior

- only show items with:
  - `status = pending_review`
  - no active failure metadata
  - real `summary`
  - real `edited_content`
- add a separate manager-facing signal for field articles blocked in processing
- do not let failed-processing articles masquerade as review-ready items

### G. Publish workspace

#### Current product rule

Publish must be trustworthy and channel-aware.

#### Required behavior

- do not allow publishing items that are not properly approved
- if XML config is invalid, stop before XML generation
- if Telegram config is invalid, stop before Telegram send
- if a selected publish channel fails, return explicit channel failure details
- do not mark articles `published` if publish operation for those articles did not complete according to the atomicity rule

### H. Web UI

All manager-facing UI must reflect fail-closed states clearly.

#### Setup / Field Directory

Show field-level health such as:

- source fetch failures
- processor failures by stage
- publish config readiness issues

#### Reviews

Show queue-only items that are genuinely ready, plus field-level warnings when processing is blocked.

#### Publish

Show channel/config validation errors inline inside the active field group.

#### General copy pattern

Messages should follow:

- what failed
- where it failed
- why it failed if known
- what the operator should do next

Example:

- `Tóm tắt AI thất bại: Claude API hết credit. Bài chưa được đưa vào hàng đợi duyệt.`

## Error Taxonomy

The system should normalize raw exceptions into operator-meaningful codes.

Recommended starter set:

- `provider_credit_exhausted`
- `provider_rate_limited`
- `provider_timeout`
- `provider_invalid_response`
- `source_fetch_failed`
- `source_normalization_failed`
- `content_filter_failed`
- `summary_failed`
- `standards_check_failed`
- `edit_failed`
- `publish_xml_failed`
- `publish_telegram_failed`
- `publish_validation_failed`

## Data Flow Changes

### Current problematic flow

`collect -> filter -> summary (or fallback) -> edit (or fallback) -> pending_review`

### Required flow

`collect -> filter -> summary -> standards -> edit -> pending_review`

with hard stops:

- any stage failure -> persist failure metadata -> exit without synthetic output

## Testing Strategy

The implementation must be locked with tests at three layers.

### Unit tests

- summary failure does not create fallback summary
- edit failure does not create fallback edited content
- content-filter technical failure does not default to pass
- publish channel validation failure does not publish any article

### Service/integration tests

- failed processor article remains blocked and never appears in pending review
- failed XML publish leaves article approved, not published
- failed Telegram publish surfaces channel error and leaves article not published according to atomicity rule

### UI tests

- review queue excludes failed-processing items
- setup/field directory show processing failure indicators
- publish group shows inline failure feedback

## Recommended Rollout Order

1. processor fail-closed first
2. review queue gating second
3. publish fail-closed third
4. setup/field directory visibility fourth
5. collector/source visibility fifth

This order removes fabricated content first, then makes the resulting blocked states visible.

## Risks

### Short-term visible impact

After this change, fewer articles may reach `pending_review` until provider/API issues are resolved.

This is expected and correct.

### Operational impact

Managers will see more explicit failures rather than synthetic output.

This may feel harsher initially, but it is more trustworthy and operationally safer.

## Success Criteria

This design is successful when:

- no user-facing AI field is generated by hidden fallback logic
- no failed AI article reaches `pending_review`
- no failed publish is marked as successful
- operators can see exactly where a pipeline item failed
- the system state is trustworthy enough that managers can act on it without guessing

## Current Status

Status: Ready for implementation planning
