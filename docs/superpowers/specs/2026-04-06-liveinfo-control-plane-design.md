# LiveInfo Control Plane and Content Operations Design

## Goal

Upgrade LiveInfo from a package-based ingestion pipeline into a field-based content operations platform. In business language, each existing `package` is treated as a `Linh vuc` (field). The system must provide centralized web control, fast Telegram operations, full-content acquisition, policy-driven filtering, AI editorial processing, and field-specific XML publishing.

## Core Decisions

- Keep the technical `package` model and database table names for now.
- Present `package` as `Linh vuc` in web UI, Telegram UX, and operator documentation.
- Use web as the primary control plane.
- Use Telegram as the fast operations and moderation plane.
- Treat all source connectors as discovery/intake channels, not final content channels.
- Always fetch and store full raw content before applying content filters.
- Separate policy types into:
  - `content_filters`
  - `priority_rules`
  - `editorial_rules`
- Manage rules as individual rows in the UI.
- Compile active rules into runtime prompts per stage.
- Processing order:
  1. discovery
  2. full fetch
  3. normalize
  4. 24h time gate
  5. filter pass 1
  6. priority scoring
  7. minimum score gate
  8. top N selection
  9. editorial rewrite
  10. compliance pass 2
  11. review
  12. publish

## Scope

### In scope

- Web control plane for field setup, source management, rules, schedules, monitoring, outputs, and quick actions.
- Telegram operations plane for review, alerts, quick actions, and test push.
- AI-assisted setup guidance for field configuration quality.
- Full-content acquisition layer for RSS, websites, social sources, and third-party APIs.
- Policy engine split into filter, priority, and editorial stages.
- Field-specific XML output folder routing and test group support.

### Out of scope for the first upgrade wave

- Breaking rename of database tables from `package` to `field`.
- Full microservice split.
- Replacing Celery/Redis/Postgres stack.
- Fully event-driven architecture.

## Business Model

### Field (`package`)

Each field is an independent content pipeline with its own:

- name
- detailed description
- sources
- content filters
- priority rules
- editorial rules
- collect/process/publish schedules
- output XML folder
- Telegram test group/channel
- setup quality score
- active/paused mode

The field description is a key runtime context and must be used to:

- assess source suitability
- guide source discovery
- guide intake relevance
- support filtering
- support ranking
- support editorial rewriting

## Architecture

### Recommended shape

Use a modular monolith with clear boundaries that follow a control-plane vs. processing-plane design.

### Control Plane modules

- `fields`
- `setup_assistant`
- `sources`
- `templates`
- `rules`
- `ops`
- `review`
- `publishing_admin`

### Processing Plane modules

- `source_discovery`
- `acquisition`
- `normalization`
- `content_filtering`
- `priority_scoring`
- `editorial_processing`
- `compliance_recheck`
- `publish_execution`

### Why this shape

- Preserves the running system and deployment model.
- Avoids risky rewrites.
- Supports future extraction into separate services if scale requires it.

## Guided Setup Assistant

The system must include an AI-assisted setup helper for field creation and maintenance.

### Responsibilities

- Explain how to enter a field name well.
- Explain how to write a useful detailed description.
- Explain how to add good sources and avoid vague sources.
- Score configuration quality.
- Warn about vague or overly broad descriptions.
- Suggest better descriptions.
- Suggest source entrypoints.
- Suggest templates.
- Suggest splitting a field that is too broad.

### Quality levels

- Technical validity: required fields exist.
- Operational validity: description and sources are usable.
- Optimization quality: configuration is strong enough for high-quality automation.

### Assistant output

- setup score
- issues list
- suggestions list
- recommended templates
- source suitability hints

## Source and Acquisition Model

### Principle

Sources are discovery channels. Final usable content comes from full-content acquisition.

### Intake stages

1. Discover item candidates from a source.
2. Deduplicate by canonical URL or external ID.
3. Fetch full original content from source URL or detail API.
4. Store raw original content.
5. Normalize into clean text and metadata.

### Supported source handling

#### RSS

- Use RSS to discover new items quickly.
- Do not treat RSS summary as final content.
- Follow the linked article and fetch full content.

#### Website sources

- Prefer configured entrypoints:
  - RSS feed
  - category page
  - tag page
  - sitemap
  - search/listing page
- Do not rely on bare root domains as the only crawl entrypoint.

#### Third-party news APIs

- Use them for discovery and metadata.
- Prefer fetching the original full article from source URL.
- Fall back to API snippet only when origin fetch is unavailable.

#### Social sources

- Prefer official or supported APIs.
- Use crawling only as fallback.
- When social posts contain outbound links, fetch the linked content if relevant.

### Acquisition state lifecycle

Each raw item should conceptually pass through:

- discovered
- fetched
- fetch_failed
- normalized

## Data Model Direction

### Keep existing core tables

- `package`
- `package_sources`
- `raw_articles`
- `processed_articles`

### Extend `package` business role

Treat it as a field in the UI and operator workflow. Add or expose field-oriented properties such as:

- collect schedule
- process schedule
- publish schedule
- output folder
- Telegram test group/channel
- setup score
- pause mode

### Extend `package_sources`

Recommended additions:

- source base URL
- source entrypoint URL
- source account ID
- fetch method
- priority weight
- health status
- last success
- last failure

### Extend `raw_articles`

Recommended role:

- store raw original material
- keep enough metadata for audit
- support acquisition lifecycle

Recommended fields include:

- source URL
- canonical URL
- raw HTML / raw JSON / raw text
- normalized text
- acquisition method
- fetch status
- normalization status

### Keep `processed_articles`

Use for:

- summary
- edited content
- workflow state
- moderation result
- publish result

### New policy tables

#### `content_filters`

- package_id
- rule_name
- severity (`hard_block`, `soft_warning`)
- instruction_text
- examples_positive
- examples_negative
- is_active
- sort_order
- source_template_id

#### `priority_rules`

- package_id
- rule_name
- instruction_text
- weight
- is_active
- sort_order

#### `editorial_rules`

- package_id
- rule_name
- instruction_text
- style_type
- is_active
- sort_order

### New template tables

- `filter_templates`
- `filter_template_rules`
- similar template tables for priority and editorial rules when needed

### New setup review table

`package_setup_reviews` should store:

- package_id
- setup score
- issues
- suggestions
- reviewed_at
- ai_model

### New operational history tables

- `job_runs`
- `publish_outputs`

## Policy Model

### Content filters

Content filters only decide:

- block
- warn
- pass

They do not define ranking or editorial style.

### Priority rules

Priority rules decide scoring and ranking. They should support:

- top N selection
- minimum score threshold
- source preference
- business importance preference

### Editorial rules

Editorial rules decide:

- tone
- format
- style
- length
- structure

### Runtime compilation

Operators manage rules separately in the UI. Runtime compiles active rules into prompt bundles for each stage:

- filter prompt bundle
- ranking prompt bundle
- editorial prompt bundle
- compliance recheck prompt bundle

## Processing Flow

### Stage 0: field setup

- field created or edited
- setup assistant reviews quality
- operator confirms field configuration

### Stage 1: discovery

- source connectors produce item candidates
- items are deduplicated

### Stage 2: full fetch

- system attempts to retrieve full content
- raw original is stored

### Stage 3: normalization

- text extracted
- HTML stripped to normalized text
- metadata standardized

### Stage 4: 24h time gate

- only content within the last 24 hours continues
- fallback to discovery time only when published time is unavailable

### Stage 5: filter pass 1

- hard block items are rejected immediately
- soft warning items remain but are marked

### Stage 6: priority scoring

- items are scored using active priority rules

### Stage 7: threshold gate and top N

- items below the minimum score are removed
- top N items are selected from the remaining pool

### Stage 8: editorial rewrite

- AI rewrites selected items using editorial rules

### Stage 9: compliance pass 2

- post-edit compliance recheck prevents rewrite drift

### Stage 10: review

- web and Telegram support human moderation

### Stage 11: publish

- XML rendered per field
- output written to field-specific folder
- test push sent if configured

## Selection Rules

Each field must support:

- `collection_window_hours` default `24`
- `top_n_per_cycle`
- `minimum_priority_score`

The system should process only items that:

- are within the last 24 hours
- pass filter stage 1
- meet the minimum score
- land inside the top N set

## Web Control Plane

### Dashboard

Must show:

- system health
- field counts by state
- source counts by type
- content pipeline counts
- queue and job state
- KPI cards
- quick actions

### Field list

Each field row should show:

- name
- state
- setup score
- source count
- collect/process/publish schedules
- output folder
- Telegram test group
- raw count today
- pass count today
- warning count today
- pending review count
- published count today
- last run
- last error
- quick actions

### Field creation flow

Use a multi-step wizard:

1. field information
2. setup assistant review
3. sources
4. content filters
5. priority rules
6. editorial rules
7. schedule and output
8. final review

### Field detail page

Use tabs:

- Overview
- Sources
- Content Filters
- Priority Rules
- Editorial Rules
- Schedule
- Output
- Jobs & Logs
- Raw Items
- Processed Items

### Deep detail views

- raw item detail
- processed item detail
- job run detail
- output detail

### Required management metrics

- setup quality score
- source health
- full fetch success rate
- filter pass/block ratio
- warning ratio
- approval ratio
- publish ratio
- API usage
- estimated cost
- top effective sources
- top failing sources

## Telegram Operations Plane

### Model

- one shared admin bot
- per-field test groups or channels

### Primary purposes

- review and moderation
- alerts
- test push
- quick operations
- quick lookup

### Command groups

#### Review

- `/pending`
- `/pending <field>`
- `/detail <id>`
- `/approve <id>`
- `/reject <id> <reason>`
- `/edit <id> <text>`

#### Quick ops

- `/collect <field>`
- `/process <field>`
- `/publish <field>`
- `/pause <field>`
- `/resume <field>`
- `/rerun <job_id>`

#### Quick lookup

- `/fields`
- `/status`
- `/stats`
- `/stats <field>`
- `/jobs`
- `/errors`
- `/sources <field>`
- `/outputs <field>`

#### Light config only

- enable or disable a rule
- set note
- set test group

Heavy configuration remains on the web.

### Alerts

Bot should notify on:

- job failure
- source failure
- publish failure
- severe warning cases
- queue backlog
- infrastructure health failures

### UX guidance

- commands should be short
- inline buttons should drive common actions
- bot should link back to web detail pages for deep actions

## Output and Publishing

### Output routing

Each field should publish to its own XML output folder.

### Modes

- test push to Telegram group/channel
- XML folder output
- optional webhook for later

### History

Publishing should store:

- file path
- publish time
- field
- article linkage
- publish status

## Operational Principles

- raw and processed content remain separated
- filters happen before editorial processing
- compliance is rechecked after editorial processing
- human review remains the final gate before official publishing
- AI should assist configuration, filtering, scoring, and editorial transformation, but not remove auditability

## Migration Strategy

### Safe evolution path

- retain existing base stack and schema foundations
- add new tables and fields incrementally
- keep `package` as the technical name
- change UI vocabulary first
- migrate policies into dedicated tables
- introduce acquisition lifecycle without breaking current raw/processed separation

### Recommended rollout order

1. UI language shift from package to field
2. field setup assistant
3. source entrypoint model and acquisition lifecycle
4. content filter tables and templates
5. priority rules and thresholds
6. editorial rules
7. web control plane expansion
8. Telegram ops expansion
9. field-specific output routing and operational dashboards

## Risks and Tradeoffs

### Risks

- field setup can still be poor if operators ignore assistant warnings
- source acquisition quality depends on good entrypoints
- social crawling remains less stable than API-based intake
- policy compilation needs careful prompt design to avoid ambiguity
- expanding web scope without clear module boundaries could recreate the current feeling of fragmentation

### Mitigations

- setup score and assistant warnings
- source suitability scoring
- template-based rule onboarding
- strong module separation
- audit tables and job history

## Final Recommendation

Proceed with a modular-monolith upgrade that keeps the current stack, keeps `package` as the technical term, treats it as `Linh vuc` in operator-facing flows, and adds a true control plane plus policy-driven processing model. This delivers the new operating model without incurring the cost and risk of a full rewrite.
