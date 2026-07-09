from __future__ import annotations

from src.core.config import settings
from src.processors.clients.claude import ClaudeClient


def build_ai_client(*, usage_recorder=None) -> ClaudeClient:
    providers = {
        "filter": settings.ai_provider_filter.strip().lower(),
        "editorial": settings.ai_provider_editorial.strip().lower(),
        "recheck": settings.ai_provider_recheck.strip().lower(),
    }
    unsupported = {stage: provider for stage, provider in providers.items() if provider != "claude"}
    if unsupported:
        stage, provider = next(iter(unsupported.items()))
        raise ValueError(f"Unsupported AI provider for {stage}: {provider}")
    return ClaudeClient(usage_recorder=usage_recorder)
