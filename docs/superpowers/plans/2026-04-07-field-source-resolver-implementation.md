# Field Source Resolver Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make collector runtime consume manager-configured `field_sources` first, while preserving fallback behavior for legacy `package_sources`.

**Architecture:** Add a small resolver layer in `src/collectors/orchestrator.py` that maps supported `field_sources` into runtime-compatible source objects. Prefer resolved field sources when available; otherwise keep the legacy `package_sources` path unchanged.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, Celery, pytest

---

### Task 1: Add failing collector tests for resolver behavior

**Files:**
- Modify: `tests/test_collectors.py`
- Test: `tests/test_collectors.py`

- [ ] Add a failing test for `field_sources` RSS being collected without any `package_sources`
- [ ] Add a failing test for legacy fallback when only `package_sources` exist
- [ ] Add a failing test that `field_sources` take precedence over `package_sources`
- [ ] Run: `.venv/bin/python -m pytest tests/test_collectors.py -q`
- [ ] Confirm the new tests fail for the expected reason before implementation

### Task 2: Implement runtime source resolver in collector orchestrator

**Files:**
- Modify: `src/collectors/orchestrator.py`
- Read: `src/core/models/field_source.py`
- Read: `src/core/models/package.py`

- [ ] Load `Package.field_sources` alongside `Package.sources`
- [ ] Add a small resolver that maps supported `field_sources` RSS-web entries into runtime source objects
- [ ] Add safe skip behavior for unsupported `field_sources`
- [ ] Update collect flow to prefer resolved `field_sources`, fallback to legacy `package_sources` if none resolve

### Task 3: Verify collector behavior stays green

**Files:**
- Modify if needed: `tests/test_collectors.py`

- [ ] Run: `.venv/bin/python -m pytest tests/test_collectors.py -q`
- [ ] Run: `.venv/bin/ruff check src/collectors/orchestrator.py tests/test_collectors.py`
- [ ] Fix any failures minimally

### Task 4: Full verification

**Files:**
- No code changes expected

- [ ] Run collector-adjacent tests if needed
- [ ] Run: `.venv/bin/python -m pytest -q`
- [ ] Record evidence before claiming Hướng B is unblocked
