from __future__ import annotations

import pytest

from src.core.config import settings
from src.processors.clients.claude import ClaudeClient
from src.processors.clients.router import build_ai_client


def test_build_ai_client_returns_claude_client_for_supported_stage_providers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ai_provider_filter", "claude")
    monkeypatch.setattr(settings, "ai_provider_editorial", "claude")
    monkeypatch.setattr(settings, "ai_provider_recheck", "claude")

    client = build_ai_client()

    assert isinstance(client, ClaudeClient)


def test_build_ai_client_rejects_unsupported_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "ai_provider_filter", "unknown")

    with pytest.raises(ValueError, match="Unsupported AI provider"):
        build_ai_client()
