# pipeline/crawler.py — Crawls URLs with a 3-backend fallback chain.
#
# Fallback order (tried sequentially per URL, stop on first success):
#   1. crawl4ai  — fast, local, no API cost. Fails on JS-heavy/bot-protected pages.
#   2. Scrapling — stealth HTTP client, no API key. Handles pages crawl4ai can't.
#   3. Firecrawl — cloud API, full JS rendering. Last resort; only used if key is set.
#
# Each backend is isolated in its own _try_* function: single responsibility,
# independent failure handling, easy to add/remove backends without touching the rest.
# The public crawl_urls() interface is unchanged — callers see no difference.

import asyncio
import ipaddress
import logging
import socket
import time
from urllib.parse import urlparse

from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
from firecrawl import FirecrawlApp
from scrapling.fetchers import AsyncFetcher

from src.config import settings

logger = logging.getLogger(__name__)

# Minimum word count to accept a page as non-empty.
# Prevents passing navigation-only or error pages to the LLM.
_MIN_WORD_COUNT = 50

# Retry config for Firecrawl 429 rate-limit responses.
# Uses time.sleep (not asyncio.sleep) — _try_firecrawl_sync runs in a thread pool.
# Backoff: 2^1=2s, 2^2=4s, 2^3=8s → max total wait 14s before giving up.
_FIRECRAWL_MAX_RETRIES = 3
_FIRECRAWL_BACKOFF_BASE = 2


def _is_safe_url(url: str) -> bool:
    """Return True only if the URL is safe to fetch (public HTTP/S endpoint).

    Blocks SSRF vectors: private/loopback/link-local IPs, non-http(s) schemes.
    All Tavily-sourced URLs pass through this before reaching any crawl backend.

    Returns False (reject) on any parse/DNS error — fail-closed is safer here.
    """
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            logger.warning("SSRF guard: rejected non-http scheme in URL: %s", url)
            return False
        hostname = parsed.hostname or ""
        ip = ipaddress.ip_address(socket.gethostbyname(hostname))
        # Reject loopback (127.x), private (10.x, 192.168.x), link-local (169.254.x), etc.
        if not ip.is_global or ip.is_loopback or ip.is_link_local or ip.is_private:
            logger.warning("SSRF guard: rejected internal/private IP %s for URL: %s", ip, url)
            return False
        return True
    except Exception as exc:
        logger.warning("SSRF guard: rejected unresolvable or malformed URL %s: %s", url, exc)
        return False


# ── Backend 1: crawl4ai ────────────────────────────────────────────────────────

async def _try_crawl4ai(url: str, config: CrawlerRunConfig) -> str | None:
    """
    Attempt to fetch a URL with crawl4ai (Playwright-based, local).

    Returns clean markdown string on success, None on failure or empty content.
    crawl4ai is the preferred backend — fastest and no API quota.
    """
    try:
        async with AsyncWebCrawler() as crawler:
            result = await crawler.arun(url=url, config=config)
            if result.success and result.markdown:
                return result.markdown
    except Exception as exc:
        logger.debug("crawl4ai failed for %s: %s", url, exc)
    return None


# ── Backend 2: Scrapling ───────────────────────────────────────────────────────

async def _try_scrapling(url: str) -> str | None:
    """
    Attempt to fetch a URL with Scrapling's AsyncFetcher (stealth HTTP).

    Scrapling impersonates a real browser at the HTTP layer — no JavaScript
    execution, but effective against basic bot detection that blocks crawl4ai.
    Returns plain text on success, None on failure or empty content.
    """
    try:
        page = await AsyncFetcher.fetch(url, stealthy_headers=True)
        text = page.get_text(separator="\n", strip=True) if page else None
        if text and len(text.split()) >= _MIN_WORD_COUNT:
            return text
    except Exception as exc:
        logger.debug("Scrapling failed for %s: %s", url, exc)
    return None


# ── Orchestrator ───────────────────────────────────────────────────────────────

async def _crawl_one(
    url: str,
    config: CrawlerRunConfig,
    semaphore: asyncio.Semaphore,
) -> dict | None:
    """
    Try each crawl backend in order, returning on the first success.

    The semaphore limits total concurrent browser/HTTP sessions across all
    in-flight calls. Firecrawl is synchronous internally — asyncio.to_thread
    wraps it to avoid blocking the event loop.
    """
    async with semaphore:
        # SSRF guard — reject internal/private URLs before touching any backend
        if not _is_safe_url(url):
            return None

        # Backend 1 — crawl4ai (preferred: local, fast, no quota)
        content = await _try_crawl4ai(url, config)
        if content:
            logger.debug("crawl4ai OK: %s", url)
            return {"url": url, "content": content}

        # Backend 2 — Scrapling (stealth HTTP, no API key needed)
        logger.debug("crawl4ai empty, trying Scrapling: %s", url)
        content = await _try_scrapling(url)
        if content:
            logger.info("Scrapling fallback OK: %s", url)
            return {"url": url, "content": content}

        # Backend 3 — Firecrawl (cloud, JS-capable, API quota)
        if settings.firecrawl_api_key:
            logger.debug("Scrapling empty, trying Firecrawl: %s", url)
            # Firecrawl SDK is synchronous — run in thread to avoid blocking the loop
            content = await asyncio.to_thread(_try_firecrawl_sync, url)
            if content:
                logger.info("Firecrawl fallback OK: %s", url)
                return {"url": url, "content": content}

        logger.warning("All backends failed for: %s", url)
        return None


def _try_firecrawl_sync(url: str) -> str | None:
    """
    Synchronous Firecrawl scrape — called via asyncio.to_thread.

    Firecrawl's Python SDK is blocking, so we run it in a thread pool to
    avoid stalling the async event loop while waiting for the cloud API.

    Retries up to _FIRECRAWL_MAX_RETRIES times on 429 rate-limit with
    exponential backoff. Uses time.sleep (not asyncio.sleep) because this
    executes in a worker thread, not the event loop.
    Any other exception fails immediately — no point retrying auth or server errors.
    """
    if not settings.firecrawl_api_key:
        return None

    app = FirecrawlApp(api_key=settings.firecrawl_api_key)

    for attempt in range(1 + _FIRECRAWL_MAX_RETRIES):
        try:
            result = app.scrape_url(url, params={"formats": ["markdown"]})
            markdown = result.get("markdown", "") if result else ""
            if markdown and len(markdown.split()) >= _MIN_WORD_COUNT:
                return markdown
            return None  # empty response — not a rate-limit, no point retrying

        except Exception as exc:
            # Only retry on 429 — the SDK surfaces it as a string in the exception
            if "429" in str(exc) and attempt < _FIRECRAWL_MAX_RETRIES:
                wait = _FIRECRAWL_BACKOFF_BASE ** (attempt + 1)
                logger.warning(
                    "[firecrawl-crawl] 429 rate-limit for %s (attempt %d/%d) — retrying in %ds",
                    url, attempt + 1, _FIRECRAWL_MAX_RETRIES, wait,
                )
                time.sleep(wait)
                continue
            logger.debug("[firecrawl-crawl] Failed for %s: %s", url, exc)
            return None

    return None  # exhausted all retries


# ── Public API ─────────────────────────────────────────────────────────────────

async def crawl_urls(urls: list[str]) -> list[dict]:
    """
    Crawl a list of URLs and return their clean text content.

    Uses a 3-backend fallback chain per URL: crawl4ai → Scrapling → Firecrawl.
    All URLs are attempted in parallel (up to max_concurrent_crawls at a time).
    Failed/empty URLs are silently skipped — never crashes the pipeline.

    Args:
        urls: Filtered URLs from snippet_filter (already vetted for relevance).

    Returns:
        List of dicts with keys: url (str), content (str).
        Only successful, non-empty crawls are included.
    """
    if not urls:
        return []

    semaphore = asyncio.Semaphore(settings.max_concurrent_crawls)

    # crawl4ai config — strip navigation chrome, require meaningful content
    config = CrawlerRunConfig(
        word_count_threshold=_MIN_WORD_COUNT,
        excluded_tags=["nav", "footer", "header", "aside", "script", "style"],
        remove_overlay_elements=True,
    )

    crawl_tasks = [_crawl_one(url, config, semaphore) for url in urls]
    raw_results = await asyncio.gather(*crawl_tasks)

    results = [r for r in raw_results if r is not None]
    logger.info("Crawled %d/%d URLs successfully", len(results), len(urls))
    return results
