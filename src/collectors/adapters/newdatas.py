from __future__ import annotations

from typing import Any

import structlog

logger = structlog.get_logger(__name__)


async def collect(source) -> list[dict[str, Any]]:
    logger.warning("newdatas collector stubbed; skipping source", source_url=getattr(source, "source_url", None))
    return []
