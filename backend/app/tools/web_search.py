"""Controlled web-search tool: http(s) results only, truncated, sanitised. No code execution."""
import asyncio
import logging
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.utils.sanitize import sanitize_untrusted

log = logging.getLogger(__name__)
MAX_RESULTS = 5
SNIPPET_CHARS = 500


def _clean(results: list[dict]) -> list[dict]:
    out = []
    for r in results:
        url = r.get("url") or r.get("href") or ""
        if urlparse(url).scheme not in ("http", "https"):
            continue
        out.append(
            {
                "title": sanitize_untrusted(r.get("title", ""), 200),
                "url": url,
                "snippet": sanitize_untrusted(r.get("content") or r.get("body") or r.get("snippet") or "", SNIPPET_CHARS),
            }
        )
    return out[:MAX_RESULTS]


async def _tavily(query: str) -> list[dict]:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(
            "https://api.tavily.com/search",
            json={"api_key": settings.TAVILY_API_KEY, "query": query, "max_results": MAX_RESULTS},
        )
        r.raise_for_status()
        return r.json().get("results", [])


def _ddg(query: str) -> list[dict]:
    from duckduckgo_search import DDGS

    with DDGS() as d:
        return list(d.text(query, max_results=MAX_RESULTS))


async def web_search(query: str) -> list[dict]:
    """Returns [{title,url,snippet}]; [] when no provider is available or the search fails."""
    query = query.strip()[:300]
    if not query:
        return []
    try:
        if settings.TAVILY_API_KEY:
            return _clean(await _tavily(query))
        return _clean(await asyncio.wait_for(asyncio.to_thread(_ddg, query), timeout=20))
    except Exception as e:  # noqa: BLE001
        log.warning("web search failed: %s", e)
        return []
