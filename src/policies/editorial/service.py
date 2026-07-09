from __future__ import annotations

from src.core.models.package import Package
from src.policies.compiler import compile_editorial_prompt


def compile_editorial_prompt_for_package(package: Package) -> str:
    return compile_editorial_prompt(
        package.name,
        package.description,
        package.editorial_rules,
        length_requirement=package.length_requirement,
    )
