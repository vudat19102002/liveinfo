# Field Schedule Slot Management and Policy Summary Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add self-service CRUD for field schedule slots and expose policy summary in field setup.

**Architecture:** Reuse the existing `ScheduleSlot` model and `validate_slot()` service. Add thin schemas, service functions, and field routes for slot CRUD. Extend `/fields/{id}/setup` with a lightweight policy summary computed from existing policy relationships.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, pytest, ruff

---

### Task 1: Add failing tests for slot CRUD and policy summary
### Task 2: Add slot schemas and service methods
### Task 3: Add slot routes and wire validation responses
### Task 4: Add policy summary to `/setup`
### Task 5: Verify targeted tests and full suite
