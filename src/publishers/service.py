from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import re
from xml.etree import ElementTree as ET

import structlog
import httpx
from jinja2 import Environment, FileSystemLoader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.models.package import Package
from src.core.models.processed_article import ProcessedArticle
from src.core.models.raw_article import RawArticle

logger = structlog.get_logger(__name__)

_TEMPLATE_DIR = Path(__file__).resolve().parent
_JINJA_ENV = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=True,
    trim_blocks=True,
    lstrip_blocks=True,
)


@dataclass(slots=True)
class PublishResult:
    published: int = 0
    files: int = 0
    failed: int = 0
    errors: list[dict[str, str | int]] | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "published": self.published,
            "files": self.files,
            "failed": self.failed,
            "errors": list(self.errors or []),
        }


@dataclass(slots=True)
class XMLFormatConfig:
    root_tag: str = "UpdatePlugContent"
    article_tag: str = "Article"
    include_summary: bool = True
    include_content: bool = True


@dataclass(slots=True)
class TelegramFormatConfig:
    mode: str = "title_summary_link"


@dataclass(slots=True)
class PublishChannelError(RuntimeError):
    channel: str
    failure_code: str
    failure_message: str

    def __init__(self, *, channel: str, failure_code: str, failure_message: str) -> None:
        super().__init__(failure_message)
        self.channel = channel
        self.failure_code = failure_code
        self.failure_message = failure_message


@dataclass(slots=True)
class PublishedArticlePayload:
    article_id: int
    package_id: int
    title: str
    summary: str
    edited_content: str
    length_chars: int | None
    index: int
    package_name: str | None

    @property
    def content(self) -> str:
        return self.edited_content or self.summary

    @property
    def before_click_message(self) -> str:
        return self.summary or self.title

    @property
    def menu_text(self) -> str:
        return self.title

    @property
    def service_key(self) -> str:
        return f"package-{self.package_id}"


def _build_payloads(
    package: Package,
    articles: list[ProcessedArticle],
    *,
    raw_titles: dict[int, str] | None = None,
) -> list[PublishedArticlePayload]:
    payloads: list[PublishedArticlePayload] = []
    for index, article in enumerate(articles, start=1):
        title = _sanitize_publish_text((raw_titles or {}).get(article.id) or f"Article {article.id}")
        summary = _sanitize_publish_text(article.summary)
        edited_content = _sanitize_publish_text(article.edited_content)
        payloads.append(
            PublishedArticlePayload(
                article_id=article.id,
                package_id=article.package_id,
                title=title,
                summary=summary,
                edited_content=edited_content,
                length_chars=article.length_chars,
                index=index,
                package_name=package.name,
            )
        )
    return payloads


def render_package_xml(
    package: Package,
    articles: list[ProcessedArticle],
    *,
    generated_at: datetime,
    raw_titles: dict[int, str] | None = None,
    xml_format: XMLFormatConfig | None = None,
) -> str:
    effective_xml_format = xml_format or XMLFormatConfig()
    if effective_xml_format == XMLFormatConfig():
        template = _JINJA_ENV.get_template("template.xml.j2")
        payloads = _build_payloads(package, articles, raw_titles=raw_titles)
        xml = template.render(
            package=package,
            articles=payloads,
            generated_at=generated_at.astimezone(timezone.utc),
            parser_version="1.0",
        )
        return xml.strip()

    payloads = _build_payloads(package, articles, raw_titles=raw_titles)
    root = ET.Element(effective_xml_format.root_tag)
    ET.SubElement(root, "GeneratedAt").text = generated_at.astimezone(timezone.utc).isoformat()
    package_node = ET.SubElement(root, "Package")
    ET.SubElement(package_node, "PackageId").text = str(package.id)
    ET.SubElement(package_node, "PackageName").text = package.name
    for payload in payloads:
        article_node = ET.SubElement(root, effective_xml_format.article_tag)
        ET.SubElement(article_node, "Index").text = str(payload.index)
        ET.SubElement(article_node, "ArticleId").text = str(payload.article_id)
        ET.SubElement(article_node, "PackageId").text = str(payload.package_id)
        ET.SubElement(article_node, "Title").text = payload.title
        if effective_xml_format.include_summary:
            ET.SubElement(article_node, "Summary").text = payload.summary
        if effective_xml_format.include_content:
            ET.SubElement(article_node, "Content").text = payload.content
    return ET.tostring(root, encoding="unicode")


def build_output_path(package_id: int, generated_at: datetime) -> Path:
    timestamp = generated_at.astimezone(timezone.utc).strftime("%Y%m%d%H%M")
    base = Path(settings.cms_output_dir).resolve()
    output = (base / f"package_{package_id}_{timestamp}.xml").resolve()
    if not str(output).startswith(str(base)):
        raise ValueError(f"Output path escapes cms_output_dir: {output}")
    return output


def _sanitize_publish_text(value: str | None) -> str:
    text = (value or "").strip()
    if not text:
        return ""

    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", text)
    text = re.sub(r"(\*\*|__|\*|_)", "", text)
    text = re.sub(r"(?m)^\s*[-*+]\s+", "", text)
    text = re.sub(r"(?m)^\s*\d+\.\s+", "", text)
    text = re.sub(r"`+", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


async def _load_raw_details(session: AsyncSession, articles: list[ProcessedArticle]) -> dict[int, dict[str, str | None]]:
    if not articles:
        return {}

    rows = await session.execute(
        select(ProcessedArticle.id, RawArticle.title, RawArticle.url)
        .join(RawArticle, RawArticle.id == ProcessedArticle.raw_article_id)
        .where(ProcessedArticle.id.in_([article.id for article in articles]))
    )
    return {
        article_id: {
            "title": title,
            "url": url,
        }
        for article_id, title, url in rows.all()
    }


def _extract_raw_titles(raw_details: dict[int, dict[str, str | None]]) -> dict[int, str]:
    return {article_id: str(detail.get("title") or f"Article {article_id}") for article_id, detail in raw_details.items()}


def _format_telegram_message(
    payload: PublishedArticlePayload,
    *,
    source_url: str | None,
    telegram_format: TelegramFormatConfig,
) -> str:
    if telegram_format.mode == "title_content":
        parts = [payload.title, payload.content]
    elif telegram_format.mode == "title_summary":
        parts = [payload.title, payload.summary]
    else:
        parts = [payload.title, payload.summary]
        if source_url:
            parts.append(f"Nguồn: {source_url}")
    return "\n\n".join(part for part in parts if part)


async def _send_telegram_messages(
    package: Package,
    payloads: list[PublishedArticlePayload],
    *,
    raw_details: dict[int, dict[str, str | None]],
    telegram_format: TelegramFormatConfig,
) -> None:
    if not settings.telegram_bot_token:
        raise PublishChannelError(
            channel="telegram",
            failure_code="publish_telegram_failed",
            failure_message="Thiếu TELEGRAM_BOT_TOKEN để publish qua Telegram.",
        )
    if not package.test_group_chat_id:
        raise PublishChannelError(
            channel="telegram",
            failure_code="publish_telegram_failed",
            failure_message="Field chưa cấu hình Telegram group test.",
        )

    api_url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    async with httpx.AsyncClient(timeout=10.0) as client:
        for payload in payloads:
            detail = raw_details.get(payload.article_id, {})
            message_text = _format_telegram_message(
                payload,
                source_url=detail.get("url"),
                telegram_format=telegram_format,
            )
            response = await client.post(
                api_url,
                json={
                    "chat_id": package.test_group_chat_id,
                    "text": message_text,
                    "disable_web_page_preview": False,
                },
            )
            try:
                response.raise_for_status()
            except Exception as exc:
                raise PublishChannelError(
                    channel="telegram",
                    failure_code="publish_telegram_failed",
                    failure_message=str(exc),
                ) from exc


async def _send_webhook(output_path: Path) -> None:
    if not settings.cms_webhook_url:
        return
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            data = {"file_path": str(output_path)}
            resp = await client.post(settings.cms_webhook_url, json=data)
            resp.raise_for_status()
            logger.info("publisher.webhook_sent", webhook_url=settings.cms_webhook_url)
    except Exception:
        logger.exception("publisher.webhook_failed", webhook_url=settings.cms_webhook_url)


async def publish_approved_articles(
    session: AsyncSession,
    *,
    generated_at: datetime | None = None,
) -> dict[str, int]:
    result = PublishResult()
    timestamp = generated_at or datetime.now(timezone.utc)

    package_ids = (
        await session.scalars(
            select(ProcessedArticle.package_id)
            .where(
                ProcessedArticle.status == "approved",
                ProcessedArticle.published_at.is_(None),
            )
            .distinct()
            .order_by(ProcessedArticle.package_id)
        )
    ).all()

    for package_id in package_ids:
        try:
            package = await session.get(Package, package_id)
            if package is None:
                logger.warning("publisher.package_missing", package_id=package_id)
                result.failed += 1
                continue

            articles = (
                await session.scalars(
                    select(ProcessedArticle)
                    .where(
                        ProcessedArticle.package_id == package_id,
                        ProcessedArticle.status == "approved",
                        ProcessedArticle.published_at.is_(None),
                    )
                    .order_by(ProcessedArticle.approved_at.asc().nulls_last(), ProcessedArticle.id.asc())
                )
            ).all()
            if not articles:
                continue

            raw_details = await _load_raw_details(session, articles)
            raw_titles = _extract_raw_titles(raw_details)
            xml = render_package_xml(package, articles, generated_at=timestamp, raw_titles=raw_titles)
            output_path = build_output_path(package_id, timestamp)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(xml, encoding="utf-8")

            for article in articles:
                article.status = "published"
                article.published_at = timestamp

            await session.commit()
            result.published += len(articles)
            result.files += 1

            await _send_webhook(output_path)
        except Exception:
            await session.rollback()
            logger.exception("publisher.publish_failed", package_id=package_id)
            result.failed += 1

    return result.as_dict()


async def publish_approved_articles_for_package(
    session: AsyncSession,
    package_id: int,
    *,
    generated_at: datetime | None = None,
    article_ids: list[int] | None = None,
    channels: list[str] | None = None,
    xml_format: XMLFormatConfig | None = None,
    telegram_format: TelegramFormatConfig | None = None,
) -> dict[str, int]:
    result = PublishResult()
    timestamp = generated_at or datetime.now(timezone.utc)
    publish_channels = list(channels or ["xml"])

    package = await session.get(Package, package_id)
    if package is None:
        logger.warning("publisher.package_missing", package_id=package_id)
        result.failed += 1
        return result.as_dict()

    articles = (
        await session.scalars(
            select(ProcessedArticle)
            .where(
                ProcessedArticle.package_id == package_id,
                ProcessedArticle.status == "approved",
                ProcessedArticle.published_at.is_(None),
                ProcessedArticle.id.in_(article_ids) if article_ids else True,
            )
            .order_by(ProcessedArticle.approved_at.asc().nulls_last(), ProcessedArticle.id.asc())
        )
    ).all()
    if not articles:
        return result.as_dict()

    output_path: Path | None = None
    try:
        raw_details = await _load_raw_details(session, articles)
        raw_titles = _extract_raw_titles(raw_details)
        payloads = _build_payloads(package, articles, raw_titles=raw_titles)

        if "xml" in publish_channels:
            try:
                xml = render_package_xml(
                    package,
                    articles,
                    generated_at=timestamp,
                    raw_titles=raw_titles,
                    xml_format=xml_format,
                )
                output_path = build_output_path(package_id, timestamp)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(xml, encoding="utf-8")
            except Exception as exc:
                raise PublishChannelError(
                    channel="xml",
                    failure_code="publish_xml_failed",
                    failure_message=str(exc),
                ) from exc

        if "telegram" in publish_channels:
            try:
                await _send_telegram_messages(
                    package,
                    payloads,
                    raw_details=raw_details,
                    telegram_format=telegram_format or TelegramFormatConfig(),
                )
            except PublishChannelError:
                raise
            except Exception as exc:
                raise PublishChannelError(
                    channel="telegram",
                    failure_code="publish_telegram_failed",
                    failure_message=str(exc),
                ) from exc

        for article in articles:
            article.status = "published"
            article.published_at = timestamp

        await session.commit()
        result.published += len(articles)
        if "xml" in publish_channels:
            result.files += 1

        if output_path is not None:
            await _send_webhook(output_path)
    except Exception as exc:
        await session.rollback()
        if output_path is not None and output_path.exists():
            output_path.unlink(missing_ok=True)
        logger.exception("publisher.publish_failed", package_id=package_id)
        result.failed += 1
        if isinstance(exc, PublishChannelError):
            result.errors = [
                {
                    "field_id": package_id,
                    "channel": exc.channel,
                    "failure_code": exc.failure_code,
                    "failure_message": exc.failure_message,
                }
            ]
        else:
            result.errors = [
                {
                    "field_id": package_id,
                    "channel": "unknown",
                    "failure_code": "publish_unknown_failed",
                    "failure_message": str(exc),
                }
            ]

    return result.as_dict()


def validate_xml(xml: str) -> None:
    """Tiny helper used by tests to ensure the rendered XML is well-formed."""

    ET.fromstring(xml)
