# pipeline/searcher.py — Runs all search queries in parallel via Tavily.
#
# Uses asyncio.gather so all queries fire simultaneously.
# Tavily's async client handles each query independently.
#
# FALLBACK: when Tavily returns a 432 rate-limit error AND FIRECRAWL_API_KEY
# is configured, the same query is retried against Firecrawl /v2/search.
# Results are normalised to the same dict shape so all callers are unaffected.
#
# Firecrawl search returns `description` where Tavily returns `content`.
# contact_finder already reads r.get('content', r.get('snippet', '')) — we
# extend that to include 'description' in the fallback normalization.

import asyncio
import logging

import httpx
from tavily import AsyncTavilyClient

from src.config import settings
from src.pipeline.stats import get_stats

logger = logging.getLogger(__name__)

# Firecrawl search endpoint
_FIRECRAWL_SEARCH_URL = "https://api.firecrawl.dev/v2/search"

# Retry config for Firecrawl 429 rate-limit responses.
# Backoff: 2^1=2s, 2^2=4s, 2^3=8s → max total wait 14s before giving up.
_FIRECRAWL_MAX_RETRIES = 3
_FIRECRAWL_BACKOFF_BASE = 2


async def _search_firecrawl(query: str, max_results: int) -> list[dict]:
    """
    Fallback search via Firecrawl /v2/search.

    Called only when Tavily returns a 432 rate-limit error and
    FIRECRAWL_API_KEY is configured. Returns results in the same
    normalised shape as Tavily so no caller needs to change.

    Retries up to _FIRECRAWL_MAX_RETRIES times on HTTP 429 with exponential
    backoff. Any other error (auth, network, server) fails immediately.

    Firecrawl response uses `description` for the snippet text.
    We copy it to `content` so the existing r.get('content', ...) chain
    in contact_finder and snippet_filter works without modification.

    Args:
        query:       Search query string.
        max_results: Max number of results to request.

    Returns:
        List of result dicts (url, title, content, query) or [] on failure.
    """
    headers = {
        "Authorization": f"Bearer {settings.firecrawl_api_key}",
        "Content-Type": "application/json",
    }
    payload = {"query": query, "limit": max_results}

    for attempt in range(1 + _FIRECRAWL_MAX_RETRIES):
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(_FIRECRAWL_SEARCH_URL, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()

            raw_results = data.get("data", {}).get("web", [])

            # Normalise to Tavily shape: description → content
            normalized = [
                {
                    "url":     r.get("url", ""),
                    "title":   r.get("title", ""),
                    "content": r.get("description", ""),  # Firecrawl calls it 'description'
                    "query":   query,
                }
                for r in raw_results
            ]
            logger.info("[firecrawl-search] '%s' → %d results", query[:60], len(normalized))
            return normalized

        except httpx.HTTPStatusError as exc:
            # Only retry on 429 — auth/server errors are not transient
            if exc.response.status_code == 429 and attempt < _FIRECRAWL_MAX_RETRIES:
                wait = _FIRECRAWL_BACKOFF_BASE ** (attempt + 1)
                logger.warning(
                    "[firecrawl-search] 429 rate-limit on '%s' (attempt %d/%d) — retrying in %ds",
                    query[:60], attempt + 1, _FIRECRAWL_MAX_RETRIES, wait,
                )
                await asyncio.sleep(wait)
                continue
            logger.warning(
                "[firecrawl-search] HTTP %d for '%s': %s",
                exc.response.status_code, query[:60], exc,
            )
            return []

        except Exception as exc:
            logger.warning("[firecrawl-search] Failed for '%s': %s", query[:60], exc)
            return []

    return []  # exhausted all retries


def _is_rate_limit(exc: Exception) -> bool:
    """Return True if the exception looks like a Tavily or Firecrawl rate-limit error.

    Tavily uses non-standard 432; standard HTTP rate-limit is 429.
    Both trigger the Firecrawl search fallback in search_all/search_one.
    """
    return "432" in str(exc) or "429" in str(exc)


async def search_all(queries: list[str]) -> list[dict]:
    """
    Run all queries against Tavily in parallel and collect results.
    Falls back to Firecrawl search on 432 rate-limit if key is configured.

    Args:
        queries: List of search query strings from query_generator.

    Returns:
        Flat list of result dicts, each with: url, title, content, query.
        Failed queries are skipped with a warning — never raises.
    """
    client = AsyncTavilyClient(api_key=settings.tavily_api_key)
    max_results = settings.max_search_results

    async def _search_one(query: str) -> list[dict]:
        """Search a single query — Tavily first, Firecrawl on rate-limit."""
        try:
            response = await client.search(
                query=query,
                max_results=max_results,
                search_depth="basic",        # basic = faster + cheaper than "advanced"
                include_raw_content=True,    # inline page text — same credit cost, skips crawl
            )
            results = response.get("results", [])
            for r in results:
                r["query"] = query
            logger.debug("Query '%s' → %d results", query[:60], len(results))
            return results
        except Exception as exc:
            # On Tavily rate-limit: fall back to Firecrawl if key is available
            if _is_rate_limit(exc) and settings.firecrawl_api_key:
                logger.warning("Tavily 432 on '%s' — falling back to Firecrawl search.", query[:60])
                return await _search_firecrawl(query, max_results)
            logger.warning("Search failed for query '%s': %s", query[:60], exc)
            return []

    # Fire all queries simultaneously
    all_results_nested = await asyncio.gather(*[_search_one(q) for q in queries])

    # Count credit usage — 1 Tavily credit per query dispatched
    get_stats().tavily_searches += len(queries)

    # Flatten: list[list[dict]] → list[dict]
    all_results = [r for batch in all_results_nested for r in batch]
    logger.info("Search complete: %d queries → %d total results", len(queries), len(all_results))
    return all_results


async def search_one(query: str, max_results: int = 3) -> list[dict]:
    """
    Run a single search query and return results.
    Used by contact_finder (Pass 2) for targeted per-company LinkedIn searches.
    Falls back to Firecrawl search on Tavily 432 rate-limit.

    Args:
        query:       The search query string.
        max_results: Number of results to request (default: 3).

    Returns:
        List of result dicts with url, title, content, query keys.
        Returns [] on failure — never raises.
    """
    client = AsyncTavilyClient(api_key=settings.tavily_api_key)
    try:
        response = await client.search(
            query=query,
            max_results=max_results,
            search_depth="basic",
            include_raw_content=False,
        )
        results = response.get("results", [])
        for r in results:
            r["query"] = query
        # Count credit usage — 1 Tavily credit per search_one() call
        get_stats().tavily_searches += 1
        logger.debug("search_one '%s' → %d results", query[:60], len(results))
        return results
    except Exception as exc:
        # On Tavily rate-limit: fall back to Firecrawl if key is available
        if _is_rate_limit(exc) and settings.firecrawl_api_key:
            logger.warning("Tavily 432 on '%s' — falling back to Firecrawl search.", query[:60])
            return await _search_firecrawl(query, max_results)
        logger.warning("search_one failed for '%s': %s", query[:60], exc)
        return []
