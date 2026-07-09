from __future__ import annotations

import httpx


async def fetch_article_html(url: str) -> tuple[str, str]:
    async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
    return str(response.url), response.text
