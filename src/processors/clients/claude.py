from __future__ import annotations

import asyncio
import inspect
import json
from dataclasses import dataclass
from typing import Any

import structlog
from anthropic import AsyncAnthropic

from src.core.config import settings
from src.core.rate_limit import RateLimitExceeded, RedisTokenBucketLimiter

logger = structlog.get_logger(__name__)


@dataclass(slots=True)
class ClaudeResponse:
    text: str


class ClaudeProviderError(RuntimeError):
    def __init__(
        self,
        *,
        stage: str,
        failure_code: str,
        failure_message: str,
        retryable: bool,
    ) -> None:
        super().__init__(failure_message)
        self.stage = stage
        self.failure_code = failure_code
        self.failure_message = failure_message
        self.retryable = retryable


def classify_provider_error(exc: Exception) -> tuple[str, str, bool]:
    if isinstance(exc, ClaudeProviderError):
        return exc.failure_code, exc.failure_message, exc.retryable

    if isinstance(exc, RateLimitExceeded) or getattr(exc, "status_code", None) == 429:
        return "rate_limit_exceeded", str(exc) or "Provider rate limit exceeded", True

    if isinstance(exc, asyncio.TimeoutError):
        return "provider_timeout", "Provider request timed out", True

    status_code = getattr(exc, "status_code", None)
    if status_code in {401, 403}:
        return "provider_auth_error", str(exc) or "Provider authentication failed", False
    if status_code in {400, 404, 422}:
        msg = str(exc).lower()
        if "too long" in msg or "context length" in msg or "too many tokens" in msg:
            return "provider_token_limit_exceeded", str(exc) or "Article exceeds AI context window", False
        return "provider_invalid_request", str(exc) or "Provider request was invalid", False
    if status_code in {408, 425, 500, 502, 503, 504}:
        return "provider_unavailable", str(exc) or "Provider temporarily unavailable", True
    if isinstance(exc, OSError):
        return "provider_connection_error", str(exc) or "Provider connection failed", True

    return "provider_error", str(exc) or exc.__class__.__name__, False


class ClaudeClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        summary_model: str | None = None,
        editor_model: str | None = None,
        filter_model: str | None = None,
        recheck_model: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        summary_max_tokens: int | None = None,
        editor_max_tokens: int | None = None,
        usage_recorder: Any | None = None,
    ) -> None:
        self.summary_model = summary_model or settings.claude_model_summary
        self.editor_model = editor_model or settings.claude_model_editor
        self.filter_model = filter_model or settings.claude_model_filter
        self.recheck_model = recheck_model or settings.claude_model_recheck
        self.timeout_seconds = timeout_seconds or settings.claude_timeout_seconds
        self.max_retries = settings.claude_max_retries if max_retries is None else max_retries
        self.summary_max_tokens = summary_max_tokens or settings.claude_summary_max_tokens
        self.editor_max_tokens = editor_max_tokens or settings.claude_editor_max_tokens
        self.usage_recorder = usage_recorder
        self.rate_limiter = self._build_rate_limiter()
        self._client = AsyncAnthropic(
            api_key=api_key or settings.claude_api_key,
            timeout=self.timeout_seconds,
            max_retries=self.max_retries,
        )

    async def summarize(self, *, title: str, content: str, package_name: str, package_description: str) -> str:
        prompt = (
            "Write a concise Vietnamese summary of this article in 2-3 sentences.\n"
            f"Package: {package_name}\n"
            f"Package description: {package_description}\n"
            f"Title: {title}\n"
            f"Article content:\n{content}"
        )
        try:
            return await self._generate(
                model=self.summary_model,
                prompt=prompt,
                max_tokens=self.summary_max_tokens,
                stage="summary",
            )
        except Exception as exc:
            logger.warning("claude.summarize_failed", error=str(exc), title=title)
            raise self._build_provider_error(stage="summary", exc=exc) from exc

    async def check_standards(
        self,
        *,
        summary: str,
        standards: list[str],
        title: str,
        content: str,
    ) -> tuple[bool, str | None]:
        standards_block = "\n".join(f"- {item}" for item in standards) or "- No active standards"
        prompt = (
            "Evaluate whether the article summary meets the package standards.\n"
            "Respond with JSON only using keys passed (boolean) and reason (string or null).\n"
            f"Standards:\n{standards_block}\n"
            f"Title: {title}\n"
            f"Summary:\n{summary}\n"
            f"Article content:\n{content}"
        )
        try:
            response_text = await self._generate(
                model=self.recheck_model,
                prompt=prompt,
                max_tokens=settings.claude_recheck_max_tokens,
                stage="standards_check",
            )
            return self._parse_standards_response(response_text)
        except Exception as exc:
            logger.warning("claude.standards_failed", error=str(exc), title=title)
            raise self._build_provider_error(stage="standards_check", exc=exc) from exc

    async def edit(
        self,
        *,
        summary: str,
        title: str,
        content: str,
        package_name: str,
        package_description: str,
        length_requirement: int | None = None,
        editorial_prompt: str | None = None,
        economy_mode: bool = False,
    ) -> str:
        base_prompt = editorial_prompt or (
            "Rewrite the article for newsroom publication in Vietnamese.\n"
            "Keep it factual, concise, and polished.\n"
            f"Package: {package_name}\n"
            f"Package description: {package_description}\n"
            + (
                f"Target length: about {length_requirement} characters.\n"
                if length_requirement
                else "No fixed length target.\n"
            )
        )
        prompt = (
            f"{base_prompt}\n"
            f"Title: {title}\n"
            f"Summary:\n{summary}\n"
            f"Article content:\n{content}"
        )
        try:
            return await self._generate(
                model=self.editor_model,
                prompt=prompt,
                max_tokens=settings.claude_economy_editor_max_tokens if economy_mode else self.editor_max_tokens,
                stage="editorial",
            )
        except Exception as exc:
            logger.warning("claude.edit_failed", error=str(exc), title=title)
            raise self._build_provider_error(stage="edit", exc=exc) from exc

    async def evaluate_content_filters(
        self,
        *,
        prompt: str,
        title: str,
        content: str,
        rules: list[Any] | None = None,
        stage: str = "content_filter",
    ) -> dict[str, Any]:
        full_prompt = f"{prompt}\nTitle: {title}\nArticle content:\n{content}"
        try:
            response_text = await self._generate(
                model=self.recheck_model if stage == "recheck" else self.filter_model,
                prompt=full_prompt,
                max_tokens=settings.claude_recheck_max_tokens if stage == "recheck" else settings.claude_filter_max_tokens,
                stage=stage,
            )
            return self._parse_content_filter_response(response_text)
        except Exception as exc:
            logger.warning("claude.content_filters_failed", error=str(exc), title=title)
            raise self._build_provider_error(stage=stage, exc=exc) from exc

    async def _generate(self, *, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        last_error: Exception | None = None
        request_tokens = self._estimate_request_tokens(prompt=prompt, max_tokens=max_tokens)
        for attempt in range(self.max_retries + 1):
            try:
                self._acquire_quota(
                    stage=stage,
                    model=model,
                    request_tokens=request_tokens,
                )
                response = await asyncio.wait_for(
                    self._client.messages.create(
                        model=model,
                        max_tokens=max_tokens,
                        messages=[{"role": "user", "content": prompt}],
                    ),
                    timeout=self.timeout_seconds,
                )
                usage = getattr(response, "usage", None)
                logger.info(
                    "claude.usage",
                    stage=stage or "unknown",
                    provider="claude",
                    model=model,
                    input_tokens=getattr(usage, "input_tokens", None),
                    output_tokens=getattr(usage, "output_tokens", None),
                )
                if self.usage_recorder is not None:
                    maybe_awaitable = self.usage_recorder(
                        stage=stage or "unknown",
                        provider="claude",
                        model=model,
                        input_tokens=getattr(usage, "input_tokens", None),
                        output_tokens=getattr(usage, "output_tokens", None),
                    )
                    if inspect.isawaitable(maybe_awaitable):
                        await maybe_awaitable
                return self._extract_text(response)
            except RateLimitExceeded:
                raise
            except Exception as exc:  # pragma: no cover - exercised in integration
                if getattr(exc, "status_code", None) == 429:
                    logger.info(
                        "claude.provider_429_mapped",
                        stage=stage or "unknown",
                        provider="claude",
                        model=model,
                        request_tokens=request_tokens,
                    )
                    raise RateLimitExceeded("Claude provider rate limit exceeded") from exc
                last_error = exc
                if attempt >= self.max_retries:
                    raise
                await asyncio.sleep(0.5 * (attempt + 1))
        raise RuntimeError("Claude generation failed") from last_error

    def _build_rate_limiter(self) -> RedisTokenBucketLimiter | None:
        if not settings.ai_rate_limit_enabled:
            return None
        redis_url = settings.ai_rate_limit_redis_url.strip() or settings.celery_broker_url
        return RedisTokenBucketLimiter(
            redis_url=redis_url,
            rpm=settings.ai_rate_limit_requests_per_minute,
            tpm=settings.ai_rate_limit_tokens_per_minute,
            namespace=settings.ai_rate_limit_namespace,
        )

    def _acquire_quota(self, *, stage: str | None, model: str, request_tokens: int) -> None:
        if self.rate_limiter is None:
            return
        try:
            self.rate_limiter.acquire(request_tokens=request_tokens)
        except RateLimitExceeded:
            logger.info(
                "claude.rate_limit_exhausted",
                stage=stage or "unknown",
                provider="claude",
                model=model,
                request_tokens=request_tokens,
            )
            raise
        logger.info(
            "claude.rate_limit_acquired",
            stage=stage or "unknown",
            provider="claude",
            model=model,
            request_tokens=request_tokens,
        )

    @staticmethod
    def _estimate_request_tokens(*, prompt: str, max_tokens: int) -> int:
        prompt_tokens = max(1, len(prompt) // 4)
        return prompt_tokens + max(1, max_tokens)

    @staticmethod
    def _build_provider_error(*, stage: str, exc: Exception) -> ClaudeProviderError:
        failure_code, failure_message, retryable = classify_provider_error(exc)
        return ClaudeProviderError(
            stage=stage,
            failure_code=failure_code,
            failure_message=failure_message,
            retryable=retryable,
        )

    @staticmethod
    def _extract_text(response: Any) -> str:
        chunks: list[str] = []
        for block in getattr(response, "content", []):
            text = getattr(block, "text", None)
            if text:
                chunks.append(text)
        return "".join(chunks).strip()

    @staticmethod
    def _parse_standards_response(text: str) -> tuple[bool, str | None]:
        raw = text.strip()
        if raw.startswith("```"):
            lines = raw.splitlines()
            inner = lines[1:] if len(lines) > 1 else lines
            if inner and inner[-1].strip().startswith("```"):
                inner = inner[:-1]
            raw = "\n".join(inner).strip()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            normalized = raw.lower()
            if normalized.startswith("pass"):
                return True, None
            if normalized.startswith("fail"):
                parts = raw.split(":", 1)
                reason = parts[1].strip() if len(parts) > 1 else raw
                return False, reason or "Standards check failed"
            return False, raw or "Standards check failed"

        passed_value = payload.get("passed")
        reason = payload.get("reason")
        if passed_value is True:
            return True, None
        return False, str(reason) if reason else "Standards check failed"

    @staticmethod
    def _parse_content_filter_response(text: str) -> dict[str, Any]:
        raw = text.strip()
        # Strip markdown code fences (e.g. ```json ... ```)
        if raw.startswith("```"):
            lines = raw.splitlines()
            inner = lines[1:] if len(lines) > 1 else lines
            if inner and inner[-1].strip().startswith("```"):
                inner = inner[:-1]
            raw = "\n".join(inner).strip()
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            normalized = raw.lower()
            if normalized.startswith("hard_block"):
                return {"status": "hard_block", "reason": raw or None, "matched_rules": []}
            if normalized.startswith("soft_warning"):
                return {"status": "soft_warning", "reason": raw or None, "matched_rules": []}
            return {"status": "hard_block", "reason": raw or "Invalid content filter response", "matched_rules": []}

        status = str(payload.get("status", "")).strip().lower()
        reason = payload.get("reason")
        matched_rules = payload.get("matched_rules") or []
        if not isinstance(matched_rules, list):
            matched_rules = [matched_rules]
        if status not in {"pass", "hard_block", "soft_warning"}:
            status = "hard_block"
            if reason is None:
                reason = raw or "Invalid content filter response"
        return {
            "status": status,
            "reason": str(reason) if reason is not None else None,
            "matched_rules": [str(rule) for rule in matched_rules if str(rule).strip()],
        }


def build_claude_client() -> ClaudeClient:
    return ClaudeClient()
