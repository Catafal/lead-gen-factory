# pipeline/crawler.py — Crawls filtered URLs with crawl4ai (async, rate-limited).
#
# A semaphore limits simultaneous browser sessions to MAX_CONCURRENT_CRAWLS.
# Failed/empty pages are silently skipped — never crashes the pipeline.

import asyncio
import logging

from crawl4ai import AsyncWebCrawler, CrawlerRunConfig

from src.config import settings

logger = logging.getLogger(__name__)


async def crawl_urls(urls: list[str]) -> list[dict]:
    """
    Crawl a list of URLs and return their clean markdown content.

    Args:
        urls: Filtered URLs from snippet_filter (already vetted for relevance).

    Returns:
        List of dicts with keys: url (str), content (str).
        Only successful, non-empty crawls are included.
    """
    if not urls:
        return []

    semaphore = asyncio.Semaphore(settings.max_concurrent_crawls)
    results: list[dict] = []

    # crawl4ai config: markdown only, no JS-heavy rendering needed for most pages
    config = CrawlerRunConfig(
        word_count_threshold=50,       # skip near-empty pages
        excluded_tags=["nav", "footer", "header", "aside", "script", "style"],
        remove_overlay_elements=True,
    )

    async def _crawl_one(url: str) -> dict | None:
        """Crawl one URL under the semaphore."""
        async with semaphore:
            try:
                async with AsyncWebCrawler() as crawler:
                    result = await crawler.arun(url=url, config=config)
                    if not result.success or not result.markdown:
                        logger.debug("Empty/failed crawl: %s", url)
                        return None
                    return {"url": url, "content": result.markdown}
            except Exception as exc:
                logger.warning("Crawl failed for %s: %s", url, exc)
                return None

    crawl_tasks = [_crawl_one(url) for url in urls]
    raw_results = await asyncio.gather(*crawl_tasks)

    # Filter out None (failed/empty crawls)
    results = [r for r in raw_results if r is not None]
    logger.info("Crawled %d/%d URLs successfully", len(results), len(urls))
    return results
