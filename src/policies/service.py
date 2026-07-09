from __future__ import annotations

import re
from typing import Any

import yaml
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.core.models.content_filter import ContentFilter
from src.core.models.editorial_rule import EditorialRule
from src.core.models.package import Package
from src.core.models.priority_rule import PriorityRule
from src.core.models.raw_article import RawArticle
from src.ops.usage import make_ai_usage_recorder
from src.policies.content_filters.service import evaluate_content_filters
from src.policies.editorial import compile_editorial_prompt_for_package
from src.policies.priority import compile_priority_prompt_for_package
from src.policies.schemas import (
    ContentFilterRuleCreate,
    ContentFilterRuleMutationResponse,
    ContentFilterRuleOut,
    ContentFilterRuleUpdate,
    ContentFilterConfig,
    EditorialRuleConfig,
    PolicyFieldSettingsMutationResponse,
    PolicyFieldSettingsOut,
    PolicyFieldSettingsUpdate,
    PolicyRuleDeleteResponse,
    PolicyWorkspaceResponse,
    PolicyWorkspaceSummary,
    PolicyCompiledPreviewResponse,
    PolicyConfig,
    PolicyExportResponse,
    PolicyFieldConfig,
    PolicyImportResponse,
    PolicyTestRequest,
    PolicyTestResponse,
    PolicyValidateResponse,
    PolicyValidationIssue,
    PriorityRuleConfig,
    SimpleRuleCreate,
    SimpleRuleMutationResponse,
    SimpleRuleOut,
    SimpleRuleUpdate,
)
from src.processors.clients.router import build_ai_client
from src.processors.selector import score_candidate


def _slugify(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower())
    return normalized.strip("_") or "field"


def _check_duplicate_names(items: list[Any], path_prefix: str) -> list[PolicyValidationIssue]:
    seen: set[str] = set()
    errors: list[PolicyValidationIssue] = []
    for index, item in enumerate(items):
        key = item.name.strip().lower()
        if key in seen:
            errors.append(
                PolicyValidationIssue(
                    path=f"{path_prefix}[{index}].name",
                    message="duplicate rule name",
                )
            )
        seen.add(key)
    return errors


def _check_duplicate_orders(items: list[Any], path_prefix: str) -> list[PolicyValidationIssue]:
    seen: set[int] = set()
    errors: list[PolicyValidationIssue] = []
    for index, item in enumerate(items):
        if item.order in seen:
            errors.append(
                PolicyValidationIssue(
                    path=f"{path_prefix}[{index}].order",
                    message="duplicate order",
                )
            )
        seen.add(item.order)
    return errors


def validate_policy_yaml(yaml_text: str) -> PolicyValidateResponse:
    try:
        raw = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        return PolicyValidateResponse(
            valid=False,
            errors=[PolicyValidationIssue(path="yaml", message=str(exc))],
            warnings=[],
            normalized=None,
        )

    try:
        config = PolicyConfig.model_validate(raw)
    except Exception as exc:
        issues: list[PolicyValidationIssue] = []
        error_items = getattr(exc, "errors", lambda: [])()
        if error_items:
            for item in error_items:
                location = ".".join(str(part) for part in item.get("loc", []))
                issues.append(
                    PolicyValidationIssue(
                        path=location or "yaml",
                        message=item.get("msg", "invalid value"),
                    )
                )
        else:
            issues.append(PolicyValidationIssue(path="yaml", message=str(exc)))
        return PolicyValidateResponse(valid=False, errors=issues, warnings=[], normalized=None)

    errors: list[PolicyValidationIssue] = []
    warnings: list[str] = []

    errors.extend(_check_duplicate_names(config.content_filters, "content_filters"))
    errors.extend(_check_duplicate_orders(config.content_filters, "content_filters"))
    errors.extend(_check_duplicate_names(config.priority_rules, "priority_rules"))
    errors.extend(_check_duplicate_orders(config.priority_rules, "priority_rules"))
    errors.extend(_check_duplicate_names(config.editorial_rules, "editorial_rules"))
    errors.extend(_check_duplicate_orders(config.editorial_rules, "editorial_rules"))

    if len(config.field.description.strip()) < 40:
        warnings.append("field.description is quite short; policy quality may be weak")
    if not any(rule.enabled and rule.severity == "hard_block" for rule in config.content_filters):
        warnings.append("no active hard_block content filter is configured")
    if config.field.minimum_priority_score < 30:
        warnings.append("minimum_priority_score is low and may admit weak candidates")

    return PolicyValidateResponse(
        valid=not errors,
        errors=errors,
        warnings=warnings,
        normalized=config.model_dump(mode="json"),
    )


async def _load_package_with_policies(session: AsyncSession, field_id: int) -> Package:
    package = await session.scalar(
        select(Package)
        .options(selectinload(Package.content_filters))
        .options(selectinload(Package.priority_rules))
        .options(selectinload(Package.editorial_rules))
        .where(Package.id == field_id)
    )
    if package is None:
        raise HTTPException(status_code=404, detail="field not found")
    return package


def _sync_content_filters(package: Package, rules: list[ContentFilterConfig]) -> int:
    existing = {rule.rule_name: rule for rule in package.content_filters}
    incoming_names = {rule.name for rule in rules}
    for rule in package.content_filters:
        if rule.rule_name not in incoming_names:
            rule.is_active = False

    for rule in rules:
        stored = existing.get(rule.name)
        if stored is None:
            package.content_filters.append(
                ContentFilter(
                    rule_name=rule.name,
                    severity=rule.severity,
                    instruction_text=rule.instruction,
                    examples_positive="\n".join(rule.examples_positive) or None,
                    examples_negative="\n".join(rule.examples_negative) or None,
                    is_active=rule.enabled,
                    sort_order=rule.order,
                )
            )
            continue
        stored.severity = rule.severity
        stored.instruction_text = rule.instruction
        stored.examples_positive = "\n".join(rule.examples_positive) or None
        stored.examples_negative = "\n".join(rule.examples_negative) or None
        stored.is_active = rule.enabled
        stored.sort_order = rule.order
    return len(rules)


def _sync_priority_rules(package: Package, rules: list[PriorityRuleConfig]) -> int:
    existing = {rule.rule_name: rule for rule in package.priority_rules}
    incoming_names = {rule.name for rule in rules}
    for rule in package.priority_rules:
        if rule.rule_name not in incoming_names:
            rule.is_active = False

    for rule in rules:
        stored = existing.get(rule.name)
        if stored is None:
            package.priority_rules.append(
                PriorityRule(
                    rule_name=rule.name,
                    instruction_text=rule.instruction,
                    is_active=rule.enabled,
                    sort_order=rule.order,
                )
            )
            continue
        stored.instruction_text = rule.instruction
        stored.is_active = rule.enabled
        stored.sort_order = rule.order
    return len(rules)


def _sync_editorial_rules(package: Package, rules: list[EditorialRuleConfig]) -> int:
    existing = {rule.rule_name: rule for rule in package.editorial_rules}
    incoming_names = {rule.name for rule in rules}
    for rule in package.editorial_rules:
        if rule.rule_name not in incoming_names:
            rule.is_active = False

    for rule in rules:
        stored = existing.get(rule.name)
        if stored is None:
            package.editorial_rules.append(
                EditorialRule(
                    rule_name=rule.name,
                    instruction_text=rule.instruction,
                    is_active=rule.enabled,
                    sort_order=rule.order,
                )
            )
            continue
        stored.instruction_text = rule.instruction
        stored.is_active = rule.enabled
        stored.sort_order = rule.order
    return len(rules)


async def import_policy_yaml(
    session: AsyncSession,
    *,
    field_id: int,
    yaml_text: str,
) -> PolicyImportResponse:
    validation = validate_policy_yaml(yaml_text)
    if not validation.valid or validation.normalized is None:
        raise HTTPException(
            status_code=400,
            detail={
                "message": "invalid policy yaml",
                "errors": [issue.model_dump() for issue in validation.errors],
            },
        )

    config = PolicyConfig.model_validate(validation.normalized)
    package = await _load_package_with_policies(session, field_id)

    package.name = config.field.name
    package.description = config.field.description
    package.collection_window_hours = config.field.collection_window_hours
    package.top_n_per_cycle = config.field.top_n_per_cycle
    package.minimum_priority_score = config.field.minimum_priority_score

    content_count = _sync_content_filters(package, config.content_filters)
    priority_count = _sync_priority_rules(package, config.priority_rules)
    editorial_count = _sync_editorial_rules(package, config.editorial_rules)

    await session.commit()
    return PolicyImportResponse(
        field_id=field_id,
        imported=True,
        content_filters=content_count,
        priority_rules=priority_count,
        editorial_rules=editorial_count,
        version=config.version,
        warnings=validation.warnings,
    )


def _split_lines(value: str | None) -> list[str]:
    if not value:
        return []
    return [line.strip() for line in value.splitlines() if line.strip()]


async def export_policy_yaml(session: AsyncSession, *, field_id: int) -> PolicyExportResponse:
    package = await _load_package_with_policies(session, field_id)
    config = PolicyConfig(
        version=1,
        field=PolicyFieldConfig(
            name=package.name,
            code=_slugify(package.name),
            description=package.description,
            collection_window_hours=package.collection_window_hours,
            top_n_per_cycle=package.top_n_per_cycle,
            minimum_priority_score=package.minimum_priority_score,
        ),
        content_filters=[
            ContentFilterConfig(
                name=rule.rule_name,
                severity=rule.severity,
                enabled=rule.is_active,
                order=rule.sort_order,
                instruction=rule.instruction_text,
                examples_positive=_split_lines(rule.examples_positive),
                examples_negative=_split_lines(rule.examples_negative),
            )
            for rule in sorted(package.content_filters, key=lambda item: (item.sort_order, item.rule_name.lower()))
        ],
        priority_rules=[
            PriorityRuleConfig(
                name=rule.rule_name,
                enabled=rule.is_active,
                order=rule.sort_order,
                instruction=rule.instruction_text,
            )
            for rule in sorted(package.priority_rules, key=lambda item: (item.sort_order, item.rule_name.lower()))
        ],
        editorial_rules=[
            EditorialRuleConfig(
                name=rule.rule_name,
                enabled=rule.is_active,
                order=rule.sort_order,
                instruction=rule.instruction_text,
            )
            for rule in sorted(package.editorial_rules, key=lambda item: (item.sort_order, item.rule_name.lower()))
        ],
    )
    yaml_text = yaml.safe_dump(
        config.model_dump(mode="json"),
        sort_keys=False,
        allow_unicode=True,
    )
    return PolicyExportResponse(yaml_text=yaml_text)


async def compiled_policy_preview(
    session: AsyncSession,
    *,
    field_id: int,
) -> PolicyCompiledPreviewResponse:
    package = await _load_package_with_policies(session, field_id)
    from src.policies import compile_content_filter_prompt

    return PolicyCompiledPreviewResponse(
        field_id=field_id,
        filter_prompt=compile_content_filter_prompt(package.name, package.description, package.content_filters),
        priority_prompt=compile_priority_prompt_for_package(package),
        editorial_prompt=compile_editorial_prompt_for_package(package),
    )


async def test_policy(
    session: AsyncSession,
    *,
    field_id: int,
    payload: PolicyTestRequest,
) -> PolicyTestResponse:
    package = await _load_package_with_policies(session, field_id)
    if payload.raw_article_id is not None:
        raw_article = await session.get(RawArticle, payload.raw_article_id)
        if raw_article is None:
            raise HTTPException(status_code=404, detail="raw article not found")
        title = raw_article.title
        content = raw_article.normalized_text or raw_article.raw_text or raw_article.raw_content
    else:
        title = (payload.title or "").strip()
        content = (payload.content or "").strip()
        if not title or not content:
            raise HTTPException(status_code=400, detail="title and content are required when raw_article_id is not provided")

    client = build_ai_client(usage_recorder=make_ai_usage_recorder(session, field_id))
    filter_result = await evaluate_content_filters(
        client=client,
        package=package,
        title=title,
        content=content,
    )
    score = score_candidate(
        title=title,
        content=content,
        keywords=package.keywords,
        published_at=None,
        package_name=package.name,
        package_description=package.description,
        priority_rule_instructions=[
            rule.instruction_text for rule in package.priority_rules if rule.is_active
        ],
    )
    meets_threshold = score >= package.minimum_priority_score
    editorial_preview: str | None = None
    if not filter_result.is_hard_block() and meets_threshold:
        editorial_preview = await client.edit(
            summary=content[:400],
            title=title,
            content=content,
            package_name=package.name,
            package_description=package.description,
            length_requirement=package.length_requirement,
            editorial_prompt=compile_editorial_prompt_for_package(package),
        )
    await session.commit()

    return PolicyTestResponse(
        field_id=field_id,
        title=title,
        filter_status=filter_result.status,
        filter_reason=filter_result.reason,
        matched_rules=filter_result.matched_rules,
        priority_score=score,
        meets_threshold=meets_threshold,
        editorial_preview=editorial_preview,
    )


async def get_policy_workspace(session: AsyncSession, *, field_id: int) -> PolicyWorkspaceResponse:
    package = await _load_package_with_policies(session, field_id)
    return PolicyWorkspaceResponse(
        field_id=field_id,
        field_settings=PolicyFieldSettingsOut(
            collection_window_hours=package.collection_window_hours,
            top_n_per_cycle=package.top_n_per_cycle,
            minimum_priority_score=package.minimum_priority_score,
        ),
        content_filters=[
            ContentFilterRuleOut(
                id=rule.id,
                name=rule.rule_name,
                severity=rule.severity,
                enabled=rule.is_active,
                order=rule.sort_order,
                instruction=rule.instruction_text,
                examples_positive=_split_lines(rule.examples_positive),
                examples_negative=_split_lines(rule.examples_negative),
            )
            for rule in sorted(package.content_filters, key=lambda item: (item.sort_order, item.rule_name.lower()))
        ],
        priority_rules=[
            SimpleRuleOut(
                id=rule.id,
                name=rule.rule_name,
                enabled=rule.is_active,
                order=rule.sort_order,
                instruction=rule.instruction_text,
            )
            for rule in sorted(package.priority_rules, key=lambda item: (item.sort_order, item.rule_name.lower()))
        ],
        editorial_rules=[
            SimpleRuleOut(
                id=rule.id,
                name=rule.rule_name,
                enabled=rule.is_active,
                order=rule.sort_order,
                instruction=rule.instruction_text,
            )
            for rule in sorted(package.editorial_rules, key=lambda item: (item.sort_order, item.rule_name.lower()))
        ],
        summary=_build_workspace_summary(package),
    )


async def update_policy_field_settings(
    session: AsyncSession,
    *,
    field_id: int,
    payload: PolicyFieldSettingsUpdate,
) -> PolicyFieldSettingsMutationResponse:
    package = await _load_package_with_policies(session, field_id)
    package.collection_window_hours = payload.collection_window_hours
    package.top_n_per_cycle = payload.top_n_per_cycle
    package.minimum_priority_score = payload.minimum_priority_score
    await session.commit()
    await session.refresh(package)
    return PolicyFieldSettingsMutationResponse(
        message="Đã cập nhật thiết lập policy",
        field_settings=PolicyFieldSettingsOut(
            collection_window_hours=package.collection_window_hours,
            top_n_per_cycle=package.top_n_per_cycle,
            minimum_priority_score=package.minimum_priority_score,
        ),
    )


async def create_content_filter_rule(
    session: AsyncSession,
    *,
    field_id: int,
    payload: ContentFilterRuleCreate,
) -> ContentFilterRuleMutationResponse:
    package = await _load_package_with_policies(session, field_id)
    rule = ContentFilter(
        package_id=package.id,
        rule_name=payload.name.strip(),
        severity=payload.severity,
        instruction_text=payload.instruction.strip(),
        examples_positive="\n".join(payload.examples_positive) or None,
        examples_negative="\n".join(payload.examples_negative) or None,
        is_active=payload.enabled,
        sort_order=payload.order,
    )
    session.add(rule)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="content filter rule name already exists")
    await session.refresh(rule)
    return ContentFilterRuleMutationResponse(message="Đã thêm rule", rule=_content_filter_to_out(rule))


async def update_content_filter_rule(
    session: AsyncSession,
    *,
    field_id: int,
    rule_id: int,
    payload: ContentFilterRuleUpdate,
) -> ContentFilterRuleMutationResponse:
    rule = await _get_content_filter_rule(session, field_id, rule_id)
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates:
        updates["name"] = updates["name"].strip()
    if "instruction" in updates:
        updates["instruction"] = updates["instruction"].strip()
    mapping = {
        "name": "rule_name",
        "severity": "severity",
        "enabled": "is_active",
        "order": "sort_order",
        "instruction": "instruction_text",
    }
    for key, attr in mapping.items():
        if key in updates:
            setattr(rule, attr, updates[key])
    if "examples_positive" in updates:
        rule.examples_positive = "\n".join(updates["examples_positive"] or []) or None
    if "examples_negative" in updates:
        rule.examples_negative = "\n".join(updates["examples_negative"] or []) or None
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="content filter rule name already exists")
    await session.refresh(rule)
    return ContentFilterRuleMutationResponse(message="Đã cập nhật rule", rule=_content_filter_to_out(rule))


async def delete_content_filter_rule(session: AsyncSession, *, field_id: int, rule_id: int) -> PolicyRuleDeleteResponse:
    rule = await _get_content_filter_rule(session, field_id, rule_id)
    await session.delete(rule)
    await session.commit()
    return PolicyRuleDeleteResponse(message="Đã xóa rule")


async def create_priority_rule(
    session: AsyncSession,
    *,
    field_id: int,
    payload: SimpleRuleCreate,
) -> SimpleRuleMutationResponse:
    package = await _load_package_with_policies(session, field_id)
    rule = PriorityRule(
        package_id=package.id,
        rule_name=payload.name.strip(),
        instruction_text=payload.instruction.strip(),
        is_active=payload.enabled,
        sort_order=payload.order,
    )
    session.add(rule)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="priority rule name already exists")
    await session.refresh(rule)
    return SimpleRuleMutationResponse(message="Đã thêm rule", rule=_simple_rule_to_out(rule))


async def update_priority_rule(
    session: AsyncSession,
    *,
    field_id: int,
    rule_id: int,
    payload: SimpleRuleUpdate,
) -> SimpleRuleMutationResponse:
    rule = await _get_priority_rule(session, field_id, rule_id)
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates:
        rule.rule_name = updates["name"].strip()
    if "instruction" in updates:
        rule.instruction_text = updates["instruction"].strip()
    if "enabled" in updates:
        rule.is_active = updates["enabled"]
    if "order" in updates:
        rule.sort_order = updates["order"]
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="priority rule name already exists")
    await session.refresh(rule)
    return SimpleRuleMutationResponse(message="Đã cập nhật rule", rule=_simple_rule_to_out(rule))


async def delete_priority_rule(session: AsyncSession, *, field_id: int, rule_id: int) -> PolicyRuleDeleteResponse:
    rule = await _get_priority_rule(session, field_id, rule_id)
    await session.delete(rule)
    await session.commit()
    return PolicyRuleDeleteResponse(message="Đã xóa rule")


async def create_editorial_rule(
    session: AsyncSession,
    *,
    field_id: int,
    payload: SimpleRuleCreate,
) -> SimpleRuleMutationResponse:
    package = await _load_package_with_policies(session, field_id)
    rule = EditorialRule(
        package_id=package.id,
        rule_name=payload.name.strip(),
        instruction_text=payload.instruction.strip(),
        is_active=payload.enabled,
        sort_order=payload.order,
    )
    session.add(rule)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="editorial rule name already exists")
    await session.refresh(rule)
    return SimpleRuleMutationResponse(message="Đã thêm rule", rule=_simple_rule_to_out(rule))


async def update_editorial_rule(
    session: AsyncSession,
    *,
    field_id: int,
    rule_id: int,
    payload: SimpleRuleUpdate,
) -> SimpleRuleMutationResponse:
    rule = await _get_editorial_rule(session, field_id, rule_id)
    updates = payload.model_dump(exclude_unset=True)
    if "name" in updates:
        rule.rule_name = updates["name"].strip()
    if "instruction" in updates:
        rule.instruction_text = updates["instruction"].strip()
    if "enabled" in updates:
        rule.is_active = updates["enabled"]
    if "order" in updates:
        rule.sort_order = updates["order"]
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="editorial rule name already exists")
    await session.refresh(rule)
    return SimpleRuleMutationResponse(message="Đã cập nhật rule", rule=_simple_rule_to_out(rule))


async def delete_editorial_rule(session: AsyncSession, *, field_id: int, rule_id: int) -> PolicyRuleDeleteResponse:
    rule = await _get_editorial_rule(session, field_id, rule_id)
    await session.delete(rule)
    await session.commit()
    return PolicyRuleDeleteResponse(message="Đã xóa rule")


async def _get_content_filter_rule(session: AsyncSession, field_id: int, rule_id: int) -> ContentFilter:
    rule = await session.scalar(
        select(ContentFilter).where(ContentFilter.package_id == field_id, ContentFilter.id == rule_id)
    )
    if rule is None:
        raise HTTPException(status_code=404, detail="content filter rule not found")
    return rule


async def _get_priority_rule(session: AsyncSession, field_id: int, rule_id: int) -> PriorityRule:
    rule = await session.scalar(
        select(PriorityRule).where(PriorityRule.package_id == field_id, PriorityRule.id == rule_id)
    )
    if rule is None:
        raise HTTPException(status_code=404, detail="priority rule not found")
    return rule


async def _get_editorial_rule(session: AsyncSession, field_id: int, rule_id: int) -> EditorialRule:
    rule = await session.scalar(
        select(EditorialRule).where(EditorialRule.package_id == field_id, EditorialRule.id == rule_id)
    )
    if rule is None:
        raise HTTPException(status_code=404, detail="editorial rule not found")
    return rule


def _content_filter_to_out(rule: ContentFilter) -> ContentFilterRuleOut:
    return ContentFilterRuleOut(
        id=rule.id,
        name=rule.rule_name,
        severity=rule.severity,
        enabled=rule.is_active,
        order=rule.sort_order,
        instruction=rule.instruction_text,
        examples_positive=_split_lines(rule.examples_positive),
        examples_negative=_split_lines(rule.examples_negative),
    )


def _simple_rule_to_out(rule: PriorityRule | EditorialRule) -> SimpleRuleOut:
    return SimpleRuleOut(
        id=rule.id,
        name=rule.rule_name,
        enabled=rule.is_active,
        order=rule.sort_order,
        instruction=rule.instruction_text,
    )


def _build_workspace_summary(package: Package) -> PolicyWorkspaceSummary:
    active_content_filters = [
        rule for rule in package.content_filters if rule.is_active and rule.rule_name.strip() and rule.instruction_text.strip()
    ]
    active_priority_rules = [
        rule for rule in package.priority_rules if rule.is_active and rule.rule_name.strip() and rule.instruction_text.strip()
    ]
    active_editorial_rules = [
        rule for rule in package.editorial_rules if rule.is_active and rule.rule_name.strip() and rule.instruction_text.strip()
    ]
    missing_groups: list[str] = []
    warnings: list[str] = []
    if not active_content_filters:
        missing_groups.append("content_filters")
    if not active_priority_rules:
        missing_groups.append("priority_rules")
    if not active_editorial_rules:
        missing_groups.append("editorial_rules")
    has_hard_block = any(rule.severity == "hard_block" for rule in active_content_filters)
    has_examples = any(
        (rule.examples_positive or "").strip() and (rule.examples_negative or "").strip()
        for rule in active_content_filters
    )
    if active_content_filters and not has_hard_block:
        warnings.append("Bộ lọc nội dung hiện chưa có quy tắc hard_block")
    if active_content_filters and not has_examples:
        warnings.append("Bộ lọc nội dung hiện chưa có ví dụ đúng và sai")
    return PolicyWorkspaceSummary(
        content_filters=len(active_content_filters),
        priority_rules=len(active_priority_rules),
        editorial_rules=len(active_editorial_rules),
        missing_groups=missing_groups,
        has_hard_block=has_hard_block,
        has_examples=has_examples,
        warnings=warnings,
    )
