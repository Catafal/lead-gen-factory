# pipeline/searcher.py — Runs all search queries in parallel via Tavily.
#
# Uses asyncio.gather so all queries fire simultaneously.
# Tavily's async client handles each query independently.

import asyncio
import logging

from tavily import AsyncTavilyClient

from src.config import settings

logger = logging.getLogger(__name__)


async def search_all(queries: list[str]) -> list[dict]:
    """
    Run all queries against Tavily in parallel and collect results.

    Args:
        queries: List of search query strings from query_generator.

    Returns:
        Flat list of result dicts, each with: url, title, snippet, query.
        Failed queries are skipped with a warning — never raises.
    """
    client = AsyncTavilyClient(api_key=settings.tavily_api_key)
    max_results = settings.max_search_results

    async def _search_one(query: str) -> list[dict]:
        """Search a single query and normalize results."""
        try:
            response = await client.search(
                query=query,
                max_results=max_results,
                search_depth="basic",        # basic = faster + cheaper than "advanced"
                include_raw_content=True,    # inline page text — same credit cost, skips crawl
            )
            results = response.get("results", [])
            # Attach the originating query for traceability
            for r in results:
                r["query"] = query
            logger.debug("Query '%s' → %d results", query[:60], len(results))
            return results
        except Exception as exc:
            logger.warning("Search failed for query '%s': %s", query[:60], exc)
            return []

    # Fire all queries simultaneously
    all_results_nested = await asyncio.gather(*[_search_one(q) for q in queries])

    # Flatten: list[list[dict]] → list[dict]
    all_results = [r for batch in all_results_nested for r in batch]
    logger.info("Search complete: %d queries → %d total results", len(queries), len(all_results))
    return all_results


async def search_one(query: str, max_results: int = 3) -> list[dict]:
    """
    Run a single Tavily search query and return results.

    Used by contact_finder (Pass 2) to do targeted per-company LinkedIn searches.
    Intentionally limited to a small max_results to keep quota usage low.

    Args:
        query:       The search query string (e.g. site:linkedin.com/in/ "HR Director" "Acme").
        max_results: Number of results to request from Tavily (default: 3).

    Returns:
        List of result dicts with url, title, snippet, query keys.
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
        logger.debug("search_one '%s' → %d results", query[:60], len(results))
        return results
    except Exception as exc:
        logger.warning("search_one failed for '%s': %s", query[:60], exc)
        return []
