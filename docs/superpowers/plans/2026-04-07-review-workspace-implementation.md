# Review Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add manager-facing review workspace APIs for pending review listing, approve, reject, and edit content.

**Architecture:** Add a lightweight `src/reviews` module with schemas, service, and router. Reuse existing `ProcessedArticle` and `RawArticle` tables; do not alter processor/publisher behavior.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, pytest, ruff

---

### Task 1: Add failing API tests for review workspace and actions
### Task 2: Add review schemas and service logic
### Task 3: Add review router and wire into app
### Task 4: Add concise operator guide for review workspace
### Task 5: Verify targeted tests and full suite
