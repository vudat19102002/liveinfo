# Ops Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add manager-facing ops workspace APIs for queue overview, field readiness overview, and manual process/publish triggers.

**Architecture:** Extend the existing `src/ops` module with lightweight schemas, service helpers, and routes. Reuse field readiness evaluation and existing Celery task names without changing processing or publishing engines.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, pytest, ruff

---

### Task 1: Add failing API tests for queue overview, readiness overview, and action triggers
### Task 2: Add ops schemas and service logic
### Task 3: Add ops routes and wire Celery trigger responses
### Task 4: Add concise guide for ops workspace
### Task 5: Verify targeted tests and full suite
