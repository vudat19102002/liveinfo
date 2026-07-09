from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from lxml import html as lxml_html

from src.core.config import settings
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle
from src.policies.content_filters.service import evaluate_content_filters
from src.policies.editorial import compile_editorial_prompt_for_package
from src.ops.usage import make_ai_usage_recorder
from src.processors.clients.claude import ClaudeClient, classify_provider_error
from src.processors.clients.router import build_ai_client
from src.processors.selector import ProcessedCandidate, score_candidate, select_top_candidates

logger = structlog.get_logger(__name__)

ALLOWED_STATUSES = {"pending_review", "approved", "rejected", "published"}
OFF_TOPIC_GENERATED_OUTPUT_REASON = "Generated output indicates the article is outside the field scope."
OFF_TOPIC_OUTPUT_MARKERS = (
    "không liên quan đến",
    "khong lien quan den",
    "không thuộc lĩnh vực",
    "khong thuoc linh vuc",
    "không đủ điều kiện để biên tập",
    "khong du dieu kien de bien tap",
    "bài này thuộc lĩnh vực",
    "bai nay thuoc linh vuc",
)
BOILERPLATE_MARKERS = (
    "display:",
    "margin:",
    "padding:",
    "width:",
    "height:",
    "font-",
    "@media",
    "/*",
    "*/",
    "body {",
    "html {",
)
TRUNCATED_TAIL_MARKERS = ("...", "…")


@dataclass(slots=True)
class ProcessingStats:
    processed: int = 0
    saved: int = 0
    rejected: int = 0
    skipped: int = 0

    def as_dict(self, package_id: int) -> dict[str, int]:
        return {
            "package_id": package_id,
            "processed": self.processed,
            "saved": self.saved,
            "rejected": self.rejected,
            "skipped": self.skipped,
        }


async def process_package(
    session: AsyncSession,
    package_id: int,
    *,
    claude_client: ClaudeClient | None = None,
    top_limit: int | None = None,
    raw_limit: int | None = None,
    economy_mode: bool = False,
) -> dict[str, int]:
    client = claude_client or build_ai_client(usage_recorder=make_ai_usage_recorder(session, package_id))
    package = await _load_package(session, package_id)
    if package is None or not package.is_active:
        return ProcessingStats().as_dict(package_id)

    batch_limit = settings.processor_raw_limit if raw_limit is None else raw_limit
    effective_top_limit = package.top_n_per_cycle if top_limit is None else top_limit
    raw_articles = await _load_pending_raw_articles(session, package_id, limit=batch_limit)
    if not raw_articles:
        return ProcessingStats().as_dict(package_id)

    active_standards = [item.standard_text for item in package.standards if item.is_active]
    editorial_prompt = compile_editorial_prompt_for_package(package)
    rejected_records: list[ProcessedArticle] = []
    candidates: list[ProcessedCandidate] = []
    normalized_contents: dict[int, str] = {}
    processing_records = await _load_processing_records(session, package.id, {article.id for article in raw_articles})
    skipped_count = 0
    stats = ProcessingStats(processed=len(raw_articles))
    window_cutoff = datetime.now(timezone.utc) - timedelta(hours=package.collection_window_hours)

    for raw_article in raw_articles:
        article_timestamp = _article_timestamp(raw_article)
        if article_timestamp < window_cutoff:
            skipped_count += 1
            continue

        cleaned_content = _select_article_content(raw_article)
        if not cleaned_content:
            skipped_count += 1
            continue

        processing_record = processing_records.get(raw_article.id)
        input_error = _validate_article_input(raw_article, cleaned_content)
        if input_error is not None:
            processing_record = await _get_or_create_processing_record(
                session,
                processing_records=processing_records,
                raw_article=raw_article,
                package_id=package.id,
            )
            await _mark_processing_data_failure(
                session,
                processing_record,
                stage="content_precheck",
                failure_code="incomplete_source_content",
                failure_message=input_error,
                retryable=True,
            )
            continue

        try:
            filter_result = await evaluate_content_filters(
                client=client,
                package=package,
                title=raw_article.title,
                content=cleaned_content,
                stage="content_filter",
            )
        except Exception as exc:
            processing_record = await _get_or_create_processing_record(
                session,
                processing_records=processing_records,
                raw_article=raw_article,
                package_id=package.id,
            )
            await _mark_processing_failure(
                session,
                processing_record,
                stage="content_filter",
                exc=exc,
            )
            continue
        if filter_result.is_hard_block():
            if processing_record is not None:
                await _finalize_processing_record(
                    session,
                    processing_record,
                    summary=cleaned_content,
                    edited_content=cleaned_content,
                    status="rejected",
                    standards_checked=False,
                    standards_passed=None,
                    warning_flags=None,
                    reject_reason=filter_result.reason,
                )
                stats.saved += 1
                stats.rejected += 1
            else:
                rejected_records.append(
                    _build_processed_article(
                        raw_article=raw_article,
                        package_id=package.id,
                        summary=cleaned_content,
                        edited_content=cleaned_content,
                        status="rejected",
                        standards_checked=False,
                        standards_passed=None,
                        warning_flags=None,
                        reject_reason=filter_result.reason,
                    )
                )
            continue

        relevance_score = score_candidate(
            title=raw_article.title,
            content=cleaned_content,
            keywords=package.keywords,
            published_at=article_timestamp,
            package_name=package.name,
            package_description=package.description,
            priority_rule_instructions=[
                rule.instruction_text for rule in package.priority_rules if rule.is_active
            ],
        )
        if relevance_score < package.minimum_priority_score:
            skipped_count += 1
            continue
        candidates.append(
            ProcessedCandidate(
                raw_article_id=raw_article.id,
                package_id=package.id,
                title=raw_article.title,
                summary="",
                edited_content="",
                warning_flags=filter_result.matched_rules if filter_result.is_soft_warning() else None,
                standards_checked=package.apply_standards,
                standards_passed=None,
                reject_reason=None,
                published_at=article_timestamp,
                relevance_score=relevance_score,
            )
        )
        normalized_contents[raw_article.id] = cleaned_content

    selected_candidates = select_top_candidates(candidates, limit=effective_top_limit)
    selected_ids = {candidate.raw_article_id for candidate in selected_candidates}
    skipped_candidates = [candidate for candidate in candidates if candidate.raw_article_id not in selected_ids]
    raw_articles_by_id = {article.id: article for article in raw_articles}

    for candidate in selected_candidates:
        raw_article = raw_articles_by_id.get(candidate.raw_article_id)
        if raw_article is None:
            continue

        cleaned_content = normalized_contents.get(raw_article.id, _select_article_content(raw_article))
        processing_record = await _get_or_create_processing_record(
            session,
            processing_records=processing_records,
            raw_article=raw_article,
            package_id=package.id,
        )

        if _processing_stage_at_least(processing_record.processing_stage, "summary_done") and processing_record.summary:
            logger.info("processor.resume_from_checkpoint", **_processing_log_fields(processing_record))
            summary = processing_record.summary
        else:
            try:
                summary = await client.summarize(
                    title=raw_article.title,
                    content=cleaned_content,
                    package_name=package.name,
                    package_description=package.description,
                )
            except Exception as exc:
                await _mark_processing_failure(
                    session,
                    processing_record,
                    stage="summary",
                    exc=exc,
                )
                continue
            summary_validation_error = _validate_generated_text(stage="summary", text=summary)
            if summary_validation_error is not None:
                await _mark_processing_data_failure(
                    session,
                    processing_record,
                    stage="summary_validation",
                    failure_code=summary_validation_error[0],
                    failure_message=summary_validation_error[1],
                    retryable=True,
                )
                continue
            if _generated_output_self_reports_off_topic(summary):
                await _finalize_processing_record(
                    session,
                    processing_record,
                    summary=summary,
                    edited_content=summary,
                    status="rejected",
                    standards_checked=False,
                    standards_passed=None,
                    warning_flags=candidate.warning_flags,
                    reject_reason=OFF_TOPIC_GENERATED_OUTPUT_REASON,
                )
                stats.saved += 1
                stats.rejected += 1
                continue
            await _persist_summary_checkpoint(session, processing_record, summary=summary)

        if package.apply_standards:
            if _processing_stage_at_least(processing_record.processing_stage, "standards_done") and processing_record.standards_checked:
                logger.info("processor.resume_from_checkpoint", **_processing_log_fields(processing_record))
                standards_checked = True
                standards_passed_value = processing_record.standards_passed
            else:
                try:
                    standards_passed, reject_reason = await client.check_standards(
                        summary=summary,
                        standards=active_standards,
                        title=raw_article.title,
                        content=cleaned_content,
                    )
                except Exception as exc:
                    await _mark_processing_failure(
                        session,
                        processing_record,
                        stage="standards_check",
                        exc=exc,
                    )
                    continue
                if not standards_passed:
                    await _finalize_processing_record(
                        session,
                        processing_record,
                        summary=summary,
                        edited_content=summary,
                        status="rejected",
                        standards_checked=True,
                        standards_passed=False,
                        warning_flags=candidate.warning_flags,
                        reject_reason=reject_reason,
                    )
                    stats.saved += 1
                    stats.rejected += 1
                    continue
                await _persist_standards_checkpoint(
                    session,
                    processing_record,
                    standards_checked=True,
                    standards_passed=True,
                )
                standards_checked = True
                standards_passed_value = True
        else:
            standards_checked = False
            standards_passed_value = None

        if _processing_stage_at_least(processing_record.processing_stage, "edit_done") and processing_record.edited_content:
            logger.info("processor.resume_from_checkpoint", **_processing_log_fields(processing_record))
            edited_content = processing_record.edited_content
        else:
            try:
                edited_content = await client.edit(
                    summary=summary,
                    title=raw_article.title,
                    content=cleaned_content,
                    package_name=package.name,
                    package_description=package.description,
                    length_requirement=package.length_requirement,
                    editorial_prompt=editorial_prompt,
                    economy_mode=economy_mode,
                )
            except Exception as exc:
                await _mark_processing_failure(
                    session,
                    processing_record,
                    stage="edit",
                    exc=exc,
                )
                continue
            edit_validation_error = _validate_generated_text(stage="edit", text=edited_content, summary=summary)
            if edit_validation_error is not None:
                await _mark_processing_data_failure(
                    session,
                    processing_record,
                    stage="edit_validation",
                    failure_code=edit_validation_error[0],
                    failure_message=edit_validation_error[1],
                    retryable=True,
                )
                continue
            if _generated_output_self_reports_off_topic(edited_content):
                await _finalize_processing_record(
                    session,
                    processing_record,
                    summary=summary,
                    edited_content=edited_content,
                    status="rejected",
                    standards_checked=standards_checked,
                    standards_passed=standards_passed_value,
                    warning_flags=candidate.warning_flags,
                    reject_reason=OFF_TOPIC_GENERATED_OUTPUT_REASON,
                )
                stats.saved += 1
                stats.rejected += 1
                continue
            await _persist_edit_checkpoint(session, processing_record, edited_content=edited_content)
        merged_warning_flags = candidate.warning_flags
        should_recheck = (not settings.processor_recheck_only_warnings) or bool(candidate.warning_flags)
        if should_recheck:
            try:
                post_edit_filter_result = await evaluate_content_filters(
                    client=client,
                    package=package,
                    title=raw_article.title,
                    content=edited_content,
                    stage="recheck",
                )
            except Exception as exc:
                await _mark_processing_failure(
                    session,
                    processing_record,
                    stage="recheck",
                    exc=exc,
                )
                continue
            merged_warning_flags = _merge_warning_flags(
                candidate.warning_flags,
                post_edit_filter_result.matched_rules if post_edit_filter_result.is_soft_warning() else None,
            )
            if post_edit_filter_result.is_hard_block():
                await _finalize_processing_record(
                    session,
                    processing_record,
                    summary=summary,
                    edited_content=edited_content,
                    status="rejected",
                    standards_checked=standards_checked,
                    standards_passed=standards_passed_value,
                    warning_flags=merged_warning_flags,
                    reject_reason=post_edit_filter_result.reason,
                )
                stats.saved += 1
                stats.rejected += 1
                continue
        await _finalize_processing_record(
            session,
            processing_record,
            summary=summary,
            edited_content=edited_content,
            status="pending_review",
            standards_checked=standards_checked,
            standards_passed=standards_passed_value,
            warning_flags=merged_warning_flags,
            reject_reason=None,
        )
        stats.saved += 1
    session.add_all(rejected_records)
    if rejected_records:
        await session.commit()

    stats.saved += len(rejected_records)
    stats.rejected += len(rejected_records)
    stats.skipped = skipped_count + len(skipped_candidates)
    return stats.as_dict(package.id)


async def process_all_ready_packages(
    session: AsyncSession,
    *,
    claude_client: ClaudeClient | None = None,
    top_limit: int | None = None,
    raw_limit: int | None = None,
    economy_mode: bool = False,
) -> dict[str, int]:
    packages = (
        await session.scalars(
            select(Package).where(
                Package.is_active.is_(True),
                Package.is_paused.is_(False),
            )
        )
    ).all()
    totals = ProcessingStats()
    processed_packages = 0
    for package in packages:
        if not await _package_has_unprocessed_raw_articles(session, package.id):
            continue
        result = await process_package(
            session,
            package.id,
            claude_client=claude_client,
            top_limit=top_limit,
            raw_limit=raw_limit,
            economy_mode=economy_mode,
        )
        totals.processed += result["processed"]
        totals.saved += result["saved"]
        totals.rejected += result["rejected"]
        totals.skipped += result["skipped"]
        processed_packages += 1
    return {
        "packages": processed_packages,
        "processed": totals.processed,
        "saved": totals.saved,
        "rejected": totals.rejected,
        "skipped": totals.skipped,
    }


async def transition_processed_article(
    session: AsyncSession,
    processed_article_id: int,
    status: str,
    *,
    reject_reason: str | None = None,
) -> ProcessedArticle:
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"Unsupported status: {status}")

    processed_article = await session.get(ProcessedArticle, processed_article_id)
    if processed_article is None:
        raise ValueError(f"Processed article not found: {processed_article_id}")

    processed_article.status = status
    if status == "approved" and processed_article.approved_at is None:
        processed_article.approved_at = datetime.now(timezone.utc)
    if status == "published" and processed_article.published_at is None:
        processed_article.published_at = datetime.now(timezone.utc)
    if status == "rejected":
        processed_article.reject_reason = reject_reason

    await session.commit()
    await session.refresh(processed_article)
    return processed_article


async def _load_package(session: AsyncSession, package_id: int) -> Package | None:
    query = (
        select(Package)
        .options(selectinload(Package.standards))
        .options(selectinload(Package.content_filters))
        .options(selectinload(Package.priority_rules))
        .options(selectinload(Package.editorial_rules))
        .where(Package.id == package_id)
    )
    return await session.scalar(query)


async def _load_pending_raw_articles(
    session: AsyncSession,
    package_id: int,
    *,
    limit: int | None = None,
) -> list[RawArticle]:
    package_membership = _raw_article_package_membership_clause(session, package_id)
    processed_exists = (
        select(1)
        .where(
            ProcessedArticle.package_id == package_id,
            ProcessedArticle.raw_article_id == RawArticle.id,
            ProcessedArticle.status.in_(tuple(ALLOWED_STATUSES)),
        )
        .exists()
    )
    query = (
        select(RawArticle)
        .where(
            package_membership,
            ~processed_exists,
        )
        .order_by(func.coalesce(RawArticle.published_at, RawArticle.collected_at).desc(), RawArticle.id.desc())
    )
    if limit is not None and limit > 0:
        query = query.limit(limit)
    return list((await session.scalars(query)).all())


async def _package_has_unprocessed_raw_articles(session: AsyncSession, package_id: int) -> bool:
    package_membership = _raw_article_package_membership_clause(session, package_id)
    pending_exists = (
        select(1)
        .select_from(RawArticle)
        .where(
            package_membership,
            ~(
                select(1)
                .where(
                    ProcessedArticle.package_id == package_id,
                    ProcessedArticle.raw_article_id == RawArticle.id,
                    ProcessedArticle.status.in_(tuple(ALLOWED_STATUSES)),
                )
                .exists()
            ),
        )
        .exists()
    )
    return bool(await session.scalar(select(pending_exists)))


def _raw_article_package_membership_clause(session: AsyncSession, package_id: int):
    bind = session.get_bind()
    dialect_name = bind.dialect.name if bind is not None else ""
    if dialect_name == "postgresql":
        return RawArticle.package_ids.contains([package_id])

    package_values = func.json_each(RawArticle.package_ids).table_valued("value")
    return select(1).select_from(package_values).where(package_values.c.value == package_id).exists()


PROCESSING_STAGE_ORDER = {
    "started": 0,
    "summary_done": 1,
    "standards_done": 2,
    "edit_done": 3,
    "finalized": 4,
}


async def _load_processing_records(
    session: AsyncSession,
    package_id: int,
    raw_article_ids: set[int],
) -> dict[int, ProcessedArticle]:
    if not raw_article_ids:
        return {}
    rows = (
        await session.scalars(
            select(ProcessedArticle).where(
                ProcessedArticle.package_id == package_id,
                ProcessedArticle.raw_article_id.in_(raw_article_ids),
                ProcessedArticle.status == "processing",
            )
        )
    ).all()
    return {row.raw_article_id: row for row in rows}


async def _get_or_create_processing_record(
    session: AsyncSession,
    *,
    processing_records: dict[int, ProcessedArticle],
    raw_article: RawArticle,
    package_id: int,
) -> ProcessedArticle:
    existing = processing_records.get(raw_article.id)
    if existing is not None:
        return existing

    now = datetime.now(timezone.utc)
    record = ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package_id,
        summary="",
        edited_content="",
        status="processing",
        standards_checked=False,
        standards_passed=None,
        warning_flags=None,
        reject_reason=None,
        length_chars=0,
        processing_stage="started",
        processing_started_at=now,
        processing_updated_at=now,
    )
    session.add(record)
    await session.commit()
    processing_records[raw_article.id] = record
    logger.info("processor.processing_record_created", **_processing_log_fields(record))
    return record


def _processing_stage_at_least(current_stage: str | None, expected_stage: str) -> bool:
    current_rank = PROCESSING_STAGE_ORDER.get(current_stage or "", -1)
    expected_rank = PROCESSING_STAGE_ORDER.get(expected_stage, -1)
    return current_rank >= expected_rank


def _processing_log_fields(processed_article: ProcessedArticle) -> dict[str, int | str | None]:
    return {
        "package_id": processed_article.package_id,
        "raw_article_id": processed_article.raw_article_id,
        "processed_article_id": processed_article.id,
        "processing_stage": processed_article.processing_stage,
    }


async def _persist_summary_checkpoint(
    session: AsyncSession,
    processed_article: ProcessedArticle,
    *,
    summary: str,
) -> None:
    processed_article.summary = summary
    _clear_processing_failure(processed_article)
    processed_article.processing_stage = "summary_done"
    processed_article.processing_updated_at = datetime.now(timezone.utc)
    await session.commit()
    logger.info("processor.summary_checkpoint_saved", **_processing_log_fields(processed_article))


async def _persist_standards_checkpoint(
    session: AsyncSession,
    processed_article: ProcessedArticle,
    *,
    standards_checked: bool,
    standards_passed: bool | None,
) -> None:
    processed_article.standards_checked = standards_checked
    processed_article.standards_passed = standards_passed
    _clear_processing_failure(processed_article)
    processed_article.processing_stage = "standards_done"
    processed_article.processing_updated_at = datetime.now(timezone.utc)
    await session.commit()
    logger.info(
        "processor.standards_checkpoint_saved",
        **_processing_log_fields(processed_article),
        standards_checked=standards_checked,
        standards_passed=standards_passed,
    )


async def _persist_edit_checkpoint(
    session: AsyncSession,
    processed_article: ProcessedArticle,
    *,
    edited_content: str,
) -> None:
    processed_article.edited_content = edited_content
    processed_article.length_chars = len(edited_content)
    _clear_processing_failure(processed_article)
    processed_article.processing_stage = "edit_done"
    processed_article.processing_updated_at = datetime.now(timezone.utc)
    await session.commit()
    logger.info(
        "processor.edit_checkpoint_saved",
        **_processing_log_fields(processed_article),
        length_chars=processed_article.length_chars,
    )


async def _finalize_processing_record(
    session: AsyncSession,
    processed_article: ProcessedArticle,
    *,
    summary: str,
    edited_content: str,
    status: str,
    standards_checked: bool,
    standards_passed: bool | None,
    warning_flags: list[str] | None,
    reject_reason: str | None,
) -> None:
    processed_article.summary = summary
    processed_article.edited_content = edited_content
    processed_article.status = status
    _clear_processing_failure(processed_article)
    processed_article.standards_checked = standards_checked
    processed_article.standards_passed = standards_passed
    processed_article.warning_flags = warning_flags
    processed_article.reject_reason = reject_reason
    processed_article.length_chars = len(edited_content)
    processed_article.processing_stage = "finalized"
    processed_article.processing_updated_at = datetime.now(timezone.utc)
    await session.commit()
    logger.info(
        "processor.processing_finalized",
        **_processing_log_fields(processed_article),
        status=status,
    )


async def _mark_processing_failure(
    session: AsyncSession,
    processed_article: ProcessedArticle,
    *,
    stage: str,
    exc: Exception,
) -> None:
    failure_code, failure_message, retryable = classify_provider_error(exc)
    processed_article.status = "processing"
    processed_article.failure_stage = stage
    processed_article.failure_code = failure_code
    processed_article.failure_message = failure_message
    processed_article.failed_at = datetime.now(timezone.utc)
    processed_article.retryable = retryable
    processed_article.processing_updated_at = datetime.now(timezone.utc)
    await session.commit()
    log_warning = getattr(logger, "warning", logger.info)
    log_warning(
        "processor.processing_failed",
        **_processing_log_fields(processed_article),
        failure_stage=stage,
        failure_code=failure_code,
        retryable=retryable,
    )


async def _mark_processing_data_failure(
    session: AsyncSession,
    processed_article: ProcessedArticle,
    *,
    stage: str,
    failure_code: str,
    failure_message: str,
    retryable: bool,
) -> None:
    processed_article.status = "processing"
    processed_article.failure_stage = stage
    processed_article.failure_code = failure_code
    processed_article.failure_message = failure_message
    processed_article.failed_at = datetime.now(timezone.utc)
    processed_article.retryable = retryable
    processed_article.processing_updated_at = datetime.now(timezone.utc)
    await session.commit()
    log_warning = getattr(logger, "warning", logger.info)
    log_warning(
        "processor.processing_data_failed",
        **_processing_log_fields(processed_article),
        failure_stage=stage,
        failure_code=failure_code,
        retryable=retryable,
    )


def _clear_processing_failure(processed_article: ProcessedArticle) -> None:
    processed_article.failure_stage = None
    processed_article.failure_code = None
    processed_article.failure_message = None
    processed_article.failed_at = None
    processed_article.retryable = False


def _build_processed_article(
    *,
    raw_article: RawArticle,
    package_id: int,
    summary: str,
    edited_content: str,
    status: str,
    standards_checked: bool,
    standards_passed: bool | None,
    warning_flags: list[str] | None,
    reject_reason: str | None,
) -> ProcessedArticle:
    return ProcessedArticle(
        raw_article_id=raw_article.id,
        package_id=package_id,
        summary=summary,
        edited_content=edited_content,
        status=status,
        standards_checked=standards_checked,
        standards_passed=standards_passed,
        warning_flags=warning_flags,
        reject_reason=reject_reason,
        length_chars=len(edited_content),
    )


def _article_timestamp(raw_article: RawArticle) -> datetime:
    timestamp = raw_article.published_at or raw_article.collected_at
    if timestamp is None:
        return datetime.now(timezone.utc)
    if timestamp.tzinfo is None:
        return timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(timezone.utc)


def _merge_warning_flags(*groups: list[str] | None) -> list[str] | None:
    merged: list[str] = []
    for group in groups:
        for flag in group or []:
            normalized = flag.strip()
            if normalized and normalized not in merged:
                merged.append(normalized)
    return merged or None


def _generated_output_self_reports_off_topic(text: str | None) -> bool:
    if not text:
        return False
    lowered = text.lower()
    return any(marker in lowered for marker in OFF_TOPIC_OUTPUT_MARKERS)


def _validate_article_input(raw_article: RawArticle, cleaned_content: str) -> str | None:
    if (
        (raw_article.source_type or "").strip().lower() == "rss"
        and (raw_article.acquisition_method or "").strip().lower() == "article_fetch"
        and (raw_article.fetch_status or "").strip().lower() != "fetched"
    ):
        return (
            "Không lấy được nội dung đầy đủ từ bài gốc (fetch_failed), hệ thống dừng theo nguyên tắc fail-closed."
        )

    if (
        (raw_article.acquisition_method or "").strip().lower() == "article_fetch"
        and (raw_article.fetch_status or "").strip().lower() == "fetched"
        and (raw_article.normalization_status or "").strip().lower() != "normalized"
    ):
        return "Nội dung bài gốc chưa được normalize đầy đủ, hệ thống dừng theo nguyên tắc fail-closed."

    stripped = cleaned_content.strip()
    if stripped.endswith(TRUNCATED_TAIL_MARKERS):
        return "Nội dung bài gốc có dấu hiệu bị cắt ngắn (...), hệ thống dừng theo nguyên tắc fail-closed."

    return None


def _normalize_for_comparison(text: str) -> str:
    return " ".join((text or "").strip().lower().split())


def _validate_generated_text(
    *,
    stage: str,
    text: str,
    summary: str | None = None,
) -> tuple[str, str] | None:
    normalized = (text or "").strip()
    if not normalized:
        return "generated_output_empty", "AI trả về nội dung rỗng, hệ thống dừng theo nguyên tắc fail-closed."
    if normalized.endswith(TRUNCATED_TAIL_MARKERS):
        return "generated_output_truncated", "AI trả về nội dung bị cắt ngắn (...), hệ thống dừng theo nguyên tắc fail-closed."

    if stage == "edit" and summary is not None:
        if _normalize_for_comparison(normalized) == _normalize_for_comparison(summary):
            return (
                "edited_content_equals_summary",
                "Nội dung biên tập trùng với tóm tắt, hệ thống dừng theo nguyên tắc fail-closed.",
            )

    return None


def _select_article_content(raw_article: RawArticle) -> str:
    for content in (raw_article.normalized_text, raw_article.raw_text, raw_article.raw_content):
        cleaned = _normalize_article_text(content or "")
        if cleaned and not _is_boilerplate_dominant_content(cleaned):
            return cleaned
    return ""


def _normalize_article_text(content: str) -> str:
    content = (content or "").strip()
    if not content:
        return ""
    try:
        text = lxml_html.fromstring(f"<div>{content}</div>").text_content()
    except (ValueError, lxml_html.ParserError):
        text = content
    return " ".join(text.split())


def _is_boilerplate_dominant_content(content: str) -> bool:
    if not content:
        return True

    lowered = content.lower()
    marker_hits = sum(marker in lowered for marker in BOILERPLATE_MARKERS)
    if marker_hits == 0:
        return False

    word_count = sum(1 for token in lowered.split() if any(char.isalpha() for char in token))
    punctuation_density = sum(lowered.count(char) for char in "{};:")

    if marker_hits >= 2 and word_count <= 24:
        return True
    if marker_hits >= 1 and punctuation_density >= 6 and word_count <= 18:
        return True
    if marker_hits >= 3 and len(lowered) <= 400:
        return True
    return False
