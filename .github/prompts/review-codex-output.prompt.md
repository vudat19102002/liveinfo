---
description: "Review code produced by Codex for LiveInfo and return prioritized findings, risks, and required fixes before merge."
argument-hint: "Provide changed files, git diff summary, or feature scope"
---
Run a strict technical review for LiveInfo changes.

Review dimensions:
- Architecture compliance with the 6-step pipeline
- DB model integrity and migration safety
- Async correctness and network timeouts
- Celery retry/idempotency behavior
- Error handling and structlog observability
- Security (secrets, input validation, unsafe parsing)
- Test coverage gaps

Response format:
1. Findings by severity with affected files
2. Open questions/assumptions
3. Minimal fix list
4. Residual risks after fixes

Rules:
- Findings must be specific and actionable.
- Prefer behavior-impacting issues over style nits.
- If no findings, state that explicitly and list testing gaps.
