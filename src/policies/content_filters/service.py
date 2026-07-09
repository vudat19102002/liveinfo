from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.core.models.package import Package
from src.policies.compiler import compile_content_filter_prompt


@dataclass(slots=True)
class ContentFilterDecision:
    status: str
    reason: str | None = None
    matched_rules: list[str] = field(default_factory=list)

    def is_hard_block(self) -> bool:
        return self.status == "hard_block"

    def is_soft_warning(self) -> bool:
        return self.status == "soft_warning"


async def evaluate_content_filters(
    *,
    client: Any,
    package: Package,
    title: str,
    content: str,
    stage: str = "content_filter",
) -> ContentFilterDecision:
    prompt = compile_content_filter_prompt(package.name, package.description, package.content_filters)
    response = await client.evaluate_content_filters(
        prompt=prompt,
        title=title,
        content=content,
        rules=package.content_filters,
        stage=stage,
    )
    return _coerce_content_filter_decision(response)


def _coerce_content_filter_decision(response: Any) -> ContentFilterDecision:
    if isinstance(response, ContentFilterDecision):
        return response
    if isinstance(response, dict):
        status = str(response.get("status", "pass")).strip().lower() or "pass"
        reason = response.get("reason")
        matched_rules = response.get("matched_rules") or []
        if not isinstance(matched_rules, list):
            matched_rules = [str(matched_rules)]
        return ContentFilterDecision(
            status=status,
            reason=str(reason) if reason is not None else None,
            matched_rules=[str(rule) for rule in matched_rules if str(rule).strip()],
        )
    if isinstance(response, str):
        return ContentFilterDecision(status=response.strip().lower() or "pass")
    return ContentFilterDecision(status="pass")
