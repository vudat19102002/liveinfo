# Publish Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add manager-facing publish workspace APIs for listing approved articles awaiting publish and manually triggering publish for a field.

**Architecture:** Add a lightweight `src/publishes` module with schemas, service, and router. Reuse `publish_approved_articles_for_package()` from `src/publishers/service.py` and existing models without changing the publish engine.

**Tech Stack:** FastAPI, SQLAlchemy async, Pydantic, pytest, ruff

---

### Task 1: Add failing API tests for publish workspace and manual publish run
### Task 2: Add publish workspace schemas and service logic
### Task 3: Add publish router and wire into app
### Task 4: Add concise guide for publish workspace
### Task 5: Verify targeted tests and full suite
