# Content Normalization Quality Design

## Problem

Full-mode testing with real Kabala tu vi feeds proved that the end-to-end flow is now operational, but some collected articles still reach `pending_review` with CSS, `@font-face`, and other boilerplate mixed into `summary` and `edited_content`.

This violates the operating principle for the system:
- known issues must be fixed at the source, not normalized away manually in review
- noisy content must not consume AI budget or leak into manager-facing queues

## Goals

- Remove HTML/CSS/technical boilerplate before articles reach AI processing.
- Prefer real article body text over whole-page text extraction.
- Prevent obviously noisy pages from entering `pending_review`.
- Preserve the working automation flow fixed on 2026-04-07.

## Non-Goals

- Building a full site-specific scraper for every source.
- Rewriting the whole acquisition architecture.
- Reprocessing historical rows already stored in `raw_articles`.

## Recommended Approach

Use an acquisition-first cleanup strategy with a processor guardrail.

### Why this approach

This fixes the root cause while also adding a second safety net:
- acquisition produces cleaner `normalized_text`
- processing prefers the cleaned fields instead of legacy `raw_content`
- obviously noisy pages are skipped or rejected before they waste review time

## Design

### 1. Improve HTML normalization in `src/acquisition/normalizer.py`

Replace the current broad `text_content()` extraction with a content-aware normalization flow:

- Parse HTML safely.
- Remove non-content nodes before text extraction:
  - `head`
  - `style`
  - `script`
  - `noscript`
  - `template`
  - `svg`
  - `canvas`
- Prefer likely article containers when present:
  - `article`
  - `main`
  - nodes with classes/ids such as `entry-content`, `post-content`, `article-content`, `content`, `post-body`, `article-body`
- Rank candidate containers by usable text density and choose the best candidate.
- Fall back to the existing generic block-text extraction when no strong content container exists.
- Normalize whitespace while preserving paragraph breaks.

This keeps the normalizer generic enough for multiple sources while materially improving the Kabala case that exposed the issue.

### 2. Prefer cleaned fields during processing in `src/processors/pipeline.py`

When building processing input, use:
- `normalized_text`
- else `raw_text`
- else `raw_content`

This ensures the processor consumes the cleanest available text instead of defaulting to the legacy field that may contain page boilerplate.

### 3. Add a boilerplate/noise guardrail in `src/processors/pipeline.py`

Introduce a light-weight heuristic to detect pages that are still mostly technical noise after normalization.

Examples of signals:
- repeated CSS markers such as `@font-face`, `font-family`, `unicode-range`, `font-display`
- unusually high punctuation/symbol density typical of CSS
- very low natural-language token density

If the cleaned content still looks dominated by boilerplate, the processor should not create a manager-reviewable draft.

Expected handling:
- mark the item as skipped for this run when the content is clearly unusable
- do not generate AI summary/editorial output for the noisy article

This protects both quality and token cost.

## Data Flow After Change

1. Collector fetches article HTML.
2. Acquisition normalizer extracts likely article body text and removes boilerplate.
3. Cleaned text is stored in `normalized_text` and `raw_text`.
4. Processor uses cleaned text first.
5. If content still looks like boilerplate, processor skips it before AI stages.
6. Only clean enough content reaches `pending_review`.

## Error Handling

- If HTML parsing fails, keep the current safe fallback behavior.
- If content-container detection is weak or ambiguous, fall back to generic extraction instead of failing collection.
- If the processor detects boilerplate-dominant text, skip the article without crashing the package run.

## Testing Strategy

### Acquisition tests

Add/extend tests to prove:
- `style` and `script` content are removed from normalized output
- Kabala-like HTML with article text plus CSS boilerplate yields only article text
- generic article markup still normalizes correctly

### Processor tests

Add tests to prove:
- processor prefers `normalized_text` over `raw_content`
- processor skips boilerplate-dominant content before summary/editorial steps
- clean articles still pass through unchanged

### Runtime verification

Re-run the real-data field 40 flow and verify:
- new pending articles no longer contain CSS/font-face boilerplate
- queue counts still move normally
- AI usage does not increase on obviously noisy rows

## Risks and Mitigations

### Risk: content extraction becomes too aggressive

Mitigation:
- keep a conservative fallback path
- test both clean-content and sparse-content pages

### Risk: boilerplate heuristic rejects borderline-valid pages

Mitigation:
- start with strong, obvious technical markers only
- treat uncertain cases conservatively

## Done Criteria

This batch is complete when:
- Kabala-style CSS/font noise no longer appears in newly processed pending-review items
- processor uses cleaned text fields first
- noisy articles are blocked from consuming summary/editorial stages
- regression tests cover both the normalization fix and the processor guardrail
