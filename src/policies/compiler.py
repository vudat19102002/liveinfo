from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(slots=True)
class _RuleLike:
    rule_name: str
    severity: str
    instruction_text: str
    is_active: bool
    sort_order: int


def compile_content_filter_prompt(
    package_name: str,
    package_description: str,
    rules: Sequence[_RuleLike],
) -> str:
    active_rules = sorted(
        (rule for rule in rules if rule.is_active),
        key=lambda rule: (rule.sort_order, rule.rule_name.lower()),
    )
    lines = [
        f"Linh vuc: {package_name}",
        f"Mo ta: {package_description}",
        "Ap dung cac rule sau:",
    ]
    if not active_rules:
        lines.append("- Khong co rule dang hoat dong")
    else:
        for rule in active_rules:
            lines.append(f"- [{rule.severity}] {rule.rule_name}: {rule.instruction_text}")
    lines.extend(
        [
            "Chi tra ve pass khi bai viet thuoc dung linh vuc va phu hop voi bo rule.",
            "Neu bai viet ngoai linh vuc thi phai tra ve hard_block.",
            "Neu bai viet chi trung mot vai tu mo ho trong ngu canh khac thi phai tra ve hard_block.",
            "Khong duoc pass bai viet ngoai linh vuc chi vi co the tom tat hoac bien tap no.",
        ]
    )
    lines.append('Tra ve JSON voi status = "pass" | "hard_block" | "soft_warning" va reason.')
    return "\n".join(lines)


def compile_priority_prompt(
    package_name: str,
    package_description: str,
    rules: Sequence[_RuleLike],
    *,
    top_n: int,
    minimum_score: int,
) -> str:
    active_rules = sorted(
        (rule for rule in rules if rule.is_active),
        key=lambda rule: (rule.sort_order, rule.rule_name.lower()),
    )
    lines = [
        f"Linh vuc: {package_name}",
        f"Mo ta: {package_description}",
        f"Top N: {top_n}",
        f"Diem toi thieu: {minimum_score}",
        "Ap dung cac rule uu tien sau:",
    ]
    for rule in active_rules:
        lines.append(f"- {rule.rule_name}: {rule.instruction_text}")
    return "\n".join(lines)


def compile_editorial_prompt(
    package_name: str,
    package_description: str,
    rules: Sequence[_RuleLike],
    *,
    length_requirement: int | None = None,
) -> str:
    active_rules = sorted(
        (rule for rule in rules if rule.is_active),
        key=lambda rule: (rule.sort_order, rule.rule_name.lower()),
    )
    length_hint = (
        f"Muc tieu do dai: khoang {length_requirement} ky tu."
        if length_requirement
        else "Khong co muc tieu do dai co dinh."
    )
    lines = [
        f"Linh vuc: {package_name}",
        f"Mo ta: {package_description}",
        length_hint,
        "Ap dung cac rule bien tap sau:",
    ]
    for rule in active_rules:
        lines.append(f"- {rule.rule_name}: {rule.instruction_text}")
    return "\n".join(lines)
