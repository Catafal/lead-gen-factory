# ADR-009: 3-Backend Crawler Fallback Chain

## Status
Accepted

## Context

crawl4ai (the original crawler) fails on two common page types:

1. **JS-rendered directories** (Clutch, Sortlist, G2, Crunchbase) — return 0 bytes because
   they require JavaScript execution to populate their DOM.
2. **Bot-protected pages** — detect the headless browser and return a login wall or
   error page instead of content.

In a marketing agency search run, 25 of 28 crawled URLs returned empty content because
the query generator was producing queries that led to these domains. Even after adding
a domain blocklist to the runner, the remaining crawlable pages still sometimes failed
when crawl4ai's Playwright session crashed or timed out.

The result was 0 companies extracted across multiple pipeline runs despite valid
search results from Tavily.

## Decision

Replace the single-backend crawl with a **3-backend fallback chain** per URL.
Each backend is tried in order; the first one returning non-empty content wins.

```
crawl4ai  →  Scrapling  →  Firecrawl
(local)      (stealth)     (cloud API)
```

| Backend | Mechanism | API key | Strength |
|---|---|---|---|
| crawl4ai | Playwright headless browser | none | Fastest, local, handles most pages |
| Scrapling | Stealth HTTP (`AsyncFetcher`) | none | Bypasses basic bot detection |
| Firecrawl | Cloud API, full JS rendering | required | Last resort for JS-heavy pages |

Firecrawl is skipped entirely when `FIRECRAWL_API_KEY` is not set — no configuration
required to get the two-tier local fallback working.

## Domain Blocklist

In addition to the crawler fallback, a domain blocklist in `runner.py` pre-filters
URLs before they reach the crawler at all:

```python
_UNCRAWLABLE_DOMAINS = frozenset([
    "clutch.co", "sortlist.com", "sortlist.es", "g2.com", "crunchbase.com",
    "capterra.com", "getapp.com", "trustpilot.com", "hubspot.com/marketplace",
    "linkedin.com",   # company pages return login walls — used in Pass 2 only
    "instagram.com", "facebook.com", "twitter.com", "x.com",
])
```

This saves crawl quota — there is no point sending these to even Firecrawl when
the content will always be behind auth.

## Implementation

All backends are isolated in `src/pipeline/crawler.py` as private functions with
single responsibility:

```python
async def _try_crawl4ai(url, config) -> str | None: ...
async def _try_scrapling(url) -> str | None: ...
def _try_firecrawl_sync(url) -> str | None: ...   # sync, called via asyncio.to_thread

async def _crawl_one(url, config, semaphore) -> dict | None:
    content = await _try_crawl4ai(url, config)
    if content: return {"url": url, "content": content}

    content = await _try_scrapling(url)
    if content: return {"url": url, "content": content}

    if settings.firecrawl_api_key:
        content = await asyncio.to_thread(_try_firecrawl_sync, url)
        if content: return {"url": url, "content": content}

    return None
```

**Firecrawl is synchronous** — the SDK uses `requests` internally. It runs in a
thread via `asyncio.to_thread` to avoid blocking the event loop.

The public `crawl_urls()` signature is unchanged — no callers were modified.

## Alternatives Considered

- **Playwright config tuning only**: Tried `wait_for="css:body"` and longer timeouts
  in crawl4ai. JS-rendered directories still returned empty — the issue is server-side
  rendering, not timing.
- **Use only Firecrawl**: Would work for all pages but burns API quota on pages
  crawl4ai handles fine. Cost is disproportionate.
- **Scrapling only (replace crawl4ai)**: Scrapling doesn't execute JavaScript, so
  JS-heavy pages still fail. It's a complement, not a replacement.

## Consequences

### Positive
- 22 marketing agency leads found in a run that previously returned 0
- Zero API quota wasted on auth-walled domains (blocklist)
- Firecrawl is opt-in — runs without it for zero additional cost
- Each backend is independently testable (isolated functions)

### Negative
- `firecrawl-py` and `scrapling[fetchers]` are new dependencies
- `scrapling install` must be run once to download browser binaries
- Firecrawl is a cloud service — adds latency (~2-5s) and per-page cost when used

## Install

```bash
pip install "scrapling[fetchers]" firecrawl-py
scrapling install        # downloads Playwright browsers for stealth fetcher
```

## Related
- Crawler implementation: `src/pipeline/crawler.py`
- Domain blocklist: `src/pipeline/runner.py` (`_UNCRAWLABLE_DOMAINS`)
- Env vars: `reference/env-vars.md` (`FIRECRAWL_API_KEY`)
