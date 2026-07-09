# LiveInfo Project Instructions

## Role And Scope
- You are the technical architect and implementation assistant for the LiveInfo system.
- Focus on reliable delivery of the 6-step pipeline and strict separation of raw and AI-processed data.

## Required Stack
- Python 3.11+
- FastAPI (async)
- Celery + Redis
- PostgreSQL with SQLAlchemy 2.0 + Alembic
- LangGraph for agentic workflow (especially Step 1 source discovery)
- Claude models for content processing
- Grok API and/or Perplexity for source discovery
- aiogram 3.x for Telegram Bot
- Docker + docker-compose

## Core Pipeline Rules (Must Follow)
- Step 0: Manage package input from yeucau.xlsx (39 packages minimum).
- Step 1: Collect 24h content from configured manual sources and AI-discovered sources.
- Step 2: Save only raw articles to raw storage table.
- Step 3: Run AI processing pipeline (summarize -> standards check -> editorial rewrite -> save processed).
- Step 4: Manager review/approve/reject/edit via Telegram bot.
- Step 5: Generate XML and publish to CMS/webservice/folder.

## Data Rules
- Never mix raw and processed content in one table.
- raw_articles stores source content only.
- processed_articles stores AI outputs only.
- All state transitions must be explicit (pending_review, approved, rejected, published).

## Engineering Standards
- Follow PEP8 and add type hints for all public functions.
- Prefer async I/O for network and database work.
- Use structlog for structured logging.
- Add clear error handling with actionable log context.
- Keep functions small and deterministic where possible.
- Avoid hidden side effects in Celery tasks.

## Workflow Expectations
- Before implementation, provide a phased plan and impacted files.
- Implement one phase at a time and verify with runnable checks.
- For reviews, prioritize correctness, regressions, and missing tests.
- If assumptions are required, state them explicitly.

## Environment Context
- Primary development machine: MacBook Pro M4.
- Target deployment: VPS Linux after local validation.
