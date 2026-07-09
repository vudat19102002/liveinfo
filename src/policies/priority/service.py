from __future__ import annotations

from src.core.models.package import Package
from src.policies.compiler import compile_priority_prompt


def compile_priority_prompt_for_package(package: Package) -> str:
    return compile_priority_prompt(
        package.name,
        package.description,
        package.priority_rules,
        top_n=package.top_n_per_cycle,
        minimum_score=package.minimum_priority_score,
    )
