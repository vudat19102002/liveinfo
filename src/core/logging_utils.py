from __future__ import annotations

import structlog


def bind_context(
    *,
    package_id: int | None = None,
    raw_article_id: int | None = None,
    processed_article_id: int | None = None,
    task_id: str | None = None,
) -> None:
    """Bind common context fields for structured logs."""

    fields: dict[str, int | str] = {}
    if package_id is not None:
        fields["package_id"] = package_id
    if raw_article_id is not None:
        fields["raw_article_id"] = raw_article_id
    if processed_article_id is not None:
        fields["processed_article_id"] = processed_article_id
    if task_id is not None:
        fields["task_id"] = task_id

    if fields:
        structlog.contextvars.bind_contextvars(**fields)
