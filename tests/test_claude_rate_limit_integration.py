from __future__ import annotations

from dataclasses import dataclass

import pytest

from src.core.rate_limit import RateLimitExceeded
from src.processors.clients import claude


class RecordingLogger:
    def __init__(self) -> None:
        self.records: list[tuple[str, dict[str, object]]] = []

    def info(self, event: str, **fields: object) -> None:
        self.records.append((event, fields))

    def warning(self, event: str, **fields: object) -> None:
        self.records.append((event, fields))


class FakeLimiter:
    def __init__(self, order: list[str], *, deny: bool = False) -> None:
        self.order = order
        self.deny = deny
        self.request_tokens: list[int] = []

    def acquire(self, *, request_tokens: int) -> None:
        self.order.append("limiter")
        self.request_tokens.append(request_tokens)
        if self.deny:
            raise RateLimitExceeded("quota denied")


class FakeMessages:
    def __init__(self, order: list[str], *, response: object | None = None, error: Exception | None = None) -> None:
        self.order = order
        self.response = response
        self.error = error
        self.calls: list[dict[str, object]] = []

    async def create(self, **kwargs):
        self.order.append("provider")
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.response


class FakeAnthropicClient:
    def __init__(self, messages: FakeMessages) -> None:
        self.messages = messages


@dataclass
class FakeUsage:
    input_tokens: int
    output_tokens: int


@dataclass
class FakeContentBlock:
    text: str


@dataclass
class FakeResponse:
    content: list[FakeContentBlock]
    usage: FakeUsage


class FakeProvider429Error(Exception):
    def __init__(self) -> None:
        super().__init__("provider rate limit")
        self.status_code = 429


class FakeProviderTokenLimitError(Exception):
    def __init__(self) -> None:
        super().__init__("prompt is too long")
        self.status_code = 400


def _make_client(*, limiter: FakeLimiter, messages: FakeMessages) -> claude.ClaudeClient:
    client = claude.ClaudeClient(
        api_key="test-key",
        summary_model="summary-model",
        editor_model="editor-model",
        filter_model="filter-model",
        recheck_model="recheck-model",
        timeout_seconds=1.0,
        max_retries=0,
    )
    client.rate_limiter = limiter
    client._client = FakeAnthropicClient(messages)
    return client


@pytest.mark.asyncio
async def test_summarize_raises_normalized_rate_limit_error_instead_of_falling_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    messages = FakeMessages([], response=None)
    limiter = FakeLimiter([], deny=False)
    client = _make_client(limiter=limiter, messages=messages)
    monkeypatch.setattr(claude, "logger", logger, raising=False)

    async def raise_rate_limit(*, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        _ = (model, prompt, max_tokens, stage)
        raise RateLimitExceeded("quota denied")

    monkeypatch.setattr(client, "_generate", raise_rate_limit)

    with pytest.raises(Exception) as exc_info:
        await client.summarize(
            title="Title",
            content="Body",
            package_name="Package",
            package_description="Description",
        )

    error = exc_info.value
    assert type(error).__name__ == "ClaudeProviderError"
    assert getattr(error, "stage", None) == "summary"
    assert getattr(error, "failure_code", None) == "rate_limit_exceeded"
    assert getattr(error, "failure_message", None) == "quota denied"
    assert getattr(error, "retryable", None) is True
    assert logger.records == [
        ("claude.summarize_failed", {"error": "quota denied", "title": "Title"})
    ]


@pytest.mark.asyncio
async def test_summarize_raises_normalized_provider_error_for_generic_exceptions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    messages = FakeMessages([], response=None)
    limiter = FakeLimiter([], deny=False)
    client = _make_client(limiter=limiter, messages=messages)
    monkeypatch.setattr(claude, "logger", logger, raising=False)

    async def raise_generic(*, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        _ = (model, prompt, max_tokens, stage)
        raise RuntimeError("generic boom")

    monkeypatch.setattr(client, "_generate", raise_generic)

    with pytest.raises(Exception) as exc_info:
        await client.summarize(
            title="Fallback title",
            content="Fallback body content",
            package_name="Package",
            package_description="Description",
        )

    error = exc_info.value
    assert type(error).__name__ == "ClaudeProviderError"
    assert getattr(error, "stage", None) == "summary"
    assert getattr(error, "failure_code", None) == "provider_error"
    assert getattr(error, "failure_message", None) == "generic boom"
    assert getattr(error, "retryable", None) is False
    assert logger.records == [
        ("claude.summarize_failed", {"error": "generic boom", "title": "Fallback title"})
    ]


@pytest.mark.asyncio
async def test_edit_raises_normalized_provider_error_for_generic_exceptions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    messages = FakeMessages([], response=None)
    limiter = FakeLimiter([], deny=False)
    client = _make_client(limiter=limiter, messages=messages)
    monkeypatch.setattr(claude, "logger", logger, raising=False)

    async def raise_generic(*, model: str, prompt: str, max_tokens: int, stage: str | None = None) -> str:
        _ = (model, prompt, max_tokens, stage)
        raise RuntimeError("editor boom")

    monkeypatch.setattr(client, "_generate", raise_generic)

    with pytest.raises(Exception) as exc_info:
        await client.edit(
            summary="Summary",
            title="Edit title",
            content="Edit body content",
            package_name="Package",
            package_description="Description",
        )

    error = exc_info.value
    assert type(error).__name__ == "ClaudeProviderError"
    assert getattr(error, "stage", None) == "edit"
    assert getattr(error, "failure_code", None) == "provider_error"
    assert getattr(error, "failure_message", None) == "editor boom"
    assert getattr(error, "retryable", None) is False
    assert logger.records == [
        ("claude.edit_failed", {"error": "editor boom", "title": "Edit title"})
    ]


@pytest.mark.asyncio
async def test_generate_calls_limiter_before_provider_and_logs_quota_acquired(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    order: list[str] = []
    response = FakeResponse(
        content=[FakeContentBlock(text="generated text")],
        usage=FakeUsage(input_tokens=12, output_tokens=7),
    )
    messages = FakeMessages(order, response=response)
    limiter = FakeLimiter(order)
    client = _make_client(limiter=limiter, messages=messages)
    monkeypatch.setattr(claude, "logger", logger, raising=False)

    result = await client._generate(model="summary-model", prompt="hello world", max_tokens=20, stage="summary")

    expected_tokens = client._estimate_request_tokens(prompt="hello world", max_tokens=20)
    assert result == "generated text"
    assert order == ["limiter", "provider"]
    assert limiter.request_tokens == [expected_tokens]
    assert (
        "claude.rate_limit_acquired",
        {
            "stage": "summary",
            "provider": "claude",
            "model": "summary-model",
            "request_tokens": expected_tokens,
        },
    ) in logger.records


@pytest.mark.asyncio
async def test_generate_limiter_denial_raises_without_calling_provider_and_logs_exhausted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    order: list[str] = []
    messages = FakeMessages(order, response=None)
    limiter = FakeLimiter(order, deny=True)
    client = _make_client(limiter=limiter, messages=messages)
    monkeypatch.setattr(claude, "logger", logger, raising=False)

    with pytest.raises(RateLimitExceeded):
        await client._generate(model="summary-model", prompt="hello world", max_tokens=20, stage="summary")

    expected_tokens = client._estimate_request_tokens(prompt="hello world", max_tokens=20)
    assert order == ["limiter"]
    assert messages.calls == []
    assert (
        "claude.rate_limit_exhausted",
        {
            "stage": "summary",
            "provider": "claude",
            "model": "summary-model",
            "request_tokens": expected_tokens,
        },
    ) in logger.records


@pytest.mark.asyncio
async def test_generate_maps_provider_429_to_rate_limit_and_logs_mapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    order: list[str] = []
    messages = FakeMessages(order, error=FakeProvider429Error())
    limiter = FakeLimiter(order)
    client = _make_client(limiter=limiter, messages=messages)
    monkeypatch.setattr(claude, "logger", logger, raising=False)

    with pytest.raises(RateLimitExceeded):
        await client._generate(model="editor-model", prompt="provider mapped", max_tokens=30, stage="editorial")

    expected_tokens = client._estimate_request_tokens(prompt="provider mapped", max_tokens=30)
    assert order == ["limiter", "provider"]
    assert (
        "claude.rate_limit_acquired",
        {
            "stage": "editorial",
            "provider": "claude",
            "model": "editor-model",
            "request_tokens": expected_tokens,
        },
    ) in logger.records
    assert (
        "claude.provider_429_mapped",
        {
            "stage": "editorial",
            "provider": "claude",
            "model": "editor-model",
            "request_tokens": expected_tokens,
        },
    ) in logger.records


@pytest.mark.asyncio
async def test_generate_maps_provider_400_too_long_to_token_limit_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    logger = RecordingLogger()
    order: list[str] = []
    messages = FakeMessages(order, error=FakeProviderTokenLimitError())
    limiter = FakeLimiter(order)
    client = _make_client(limiter=limiter, messages=messages)
    monkeypatch.setattr(claude, "logger", logger, raising=False)

    with pytest.raises(Exception) as exc_info:
        await client.summarize(
            title="Title",
            content="Body",
            package_name="Package",
            package_description="Description",
        )

    error = exc_info.value
    assert type(error).__name__ == "ClaudeProviderError"
    assert getattr(error, "failure_code", None) == "provider_token_limit_exceeded"
    assert getattr(error, "retryable", None) is False


def test_parse_standards_response_treats_truthy_non_boolean_as_failure() -> None:
    passed, reason = claude.ClaudeClient._parse_standards_response('{"passed": "false", "reason": "schema mismatch"}')

    assert passed is False
    assert reason == "schema mismatch"


def test_parse_content_filter_response_fails_closed_on_unknown_status() -> None:
    result = claude.ClaudeClient._parse_content_filter_response('{"status": "block", "reason": "bad schema"}')

    assert result["status"] == "hard_block"
    assert result["reason"] == "bad schema"


def test_parse_content_filter_response_fails_closed_on_non_json_text() -> None:
    result = claude.ClaudeClient._parse_content_filter_response("provider apology instead of JSON")

    assert result["status"] == "hard_block"
    assert result["reason"] == "provider apology instead of JSON"
