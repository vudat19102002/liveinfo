---
description: "Create a detailed implementation plan for one selected LiveInfo phase with exact files, tasks, dependencies, risks, and verification steps."
argument-hint: "Enter phase name or scope, for example: 'Phase 2 Step 0 + Step 1 collectors'"
---
Create a phase execution plan for LiveInfo with this structure:

1. Scope and objective
2. Prerequisites
3. File-by-file work items
4. Dependency updates (pyproject and environment)
5. Database or migration impact
6. Task orchestration impact (Celery/LangGraph)
7. Risks and mitigations
8. Definition of done and verification checklist

Hard constraints:
- Respect the required stack.
- Keep raw and processed storage separated.
- Follow PEP8, type hints, async design, and structlog.
- Do not generate code unless explicitly requested.
