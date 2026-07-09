# Policy Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add manager-facing policy workspace APIs for field settings and rule-level CRUD while keeping existing YAML-based policy APIs.

**Architecture:** Extend `src/policies` schemas/service and reuse `src/fields/router.py` policy namespace. Preserve current validate/import/export/preview/test flows.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, pytest, ruff

---

### Task 1: Add failing API tests for policy workspace and rule CRUD
### Task 2: Add workspace schemas and service helpers
### Task 3: Add policy workspace routes
### Task 4: Add concise guide for manager-facing policy workspace
### Task 5: Verify targeted tests and full suite
