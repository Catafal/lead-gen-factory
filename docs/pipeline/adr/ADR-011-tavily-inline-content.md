# ADR-011: Tavily Inline Content and Website Resolution Fallback

## Status

Accepted

## Context

Two related pain points emerged after the initial pipeline was running in production:

### 1. Redundant network calls in Pass 1

The original flow was:

```
Tavily search → get URLs → crawl each URL → extract companies
```

Tavily's `basic` search already fetches page content server-side. The pipeline was
discarding that content and then re-fetching the same URLs through crawl4ai/Scrapling,
adding latency and burning crawl concurrency slots for no gain.

### 2. Companies with no website

When a company is discovered from a news article or a blog post (e.g.
`"Acme Corp raises €5M..."` on TechCrunch), the `company_extractor` agent returns
`website=None` because the source page doesn't link to the company's own domain.

With no website:

- The lead's `website` column in the CSV/Sheet is empty
- Outreach teams have to manually look up the URL
- The data feels incomplete even when the company is a strong ICP fit

## Decision

### 1. Enable `include_raw_content=True` in Tavily searches

`searcher.py` now passes `include_raw_content=True` to every Tavily query. Tavily
returns the page text inline at the same credit cost as a basic search without content.

In `runner.py` (`_pass1_discover_companies`), the pipeline:

1. Builds a `tavily_content: dict[str, str]` map from `raw_content` fields,
   filtering out responses with fewer than `_MIN_CONTENT_WORDS = 50` words.
2. For filtered URLs where Tavily already has content, creates `tavily_pages`
   directly — **no crawl needed**.
3. Only sends URLs **not** covered by Tavily to `crawl_urls()`.

Result: `crawl_urls()` is called for a subset of URLs, reducing latency and
freeing up crawl concurrency for genuinely JS-heavy pages.

```python
tavily_content = {
    r["url"]: r["raw_content"]
    for r in raw_results
    if r.get("raw_content") and len(r["raw_content"].split()) >= _MIN_CONTENT_WORDS
}
tavily_pages = [{"url": u, "content": tavily_content[u]} for u in filtered_urls if u in tavily_content]
urls_to_crawl = [u for u in filtered_urls if u not in tavily_content]
pages = tavily_pages + crawled_pages
```

### 2. Website resolution fallback via `_resolve_website()`

After deduplication, companies without a website are resolved in a parallel batch:

```python
missing_website = [c for c in unique if not c.website]
resolved = await asyncio.gather(*[_resolve_website(c.business) for c in missing_website])
```

`_resolve_website()` fires a single Tavily query: `"<company name>" official website`.
It scans the results and returns the first URL that:

- Is a valid HTTP/HTTPS URL
- Does **not** belong to a known third-party domain (news outlets, directories, social
  networks) — filtered via `_SKIP_DOMAINS_FOR_WEBSITE`

The root domain is extracted with `urlparse` and returned as `https://company.com`.

Resolution runs after deduplication to avoid paying the cost for companies that are
filtered out before Pass 2. Because it uses `asyncio.gather`, all resolutions fire
in parallel.

### 3. `search_one()` helper

A lightweight `search_one(query: str) -> list[dict]` function was added to `searcher.py`.
It executes a single Tavily query and returns the results list. Used exclusively by
`_resolve_website()` to keep website resolution isolated from the multi-query `search_all`
path.

## Directory Domain Handling

The rename of `_UNCRAWLABLE_DOMAINS` → `_DIRECTORY_DOMAINS` reflects the new semantics:
these domains are only skipped when `FIRECRAWL_API_KEY` is **not** set. When Firecrawl
is available, directory pages (Clutch, G2, Sortlist…) are included in the crawl because
Firecrawl can render their JS content.

## Alternatives Considered

- **Always crawl, ignore Tavily content** — The original approach. Wastes API calls and
  adds latency. Rejected in favour of reusing already-fetched content.
- **`search_depth="advanced"`** — Returns higher-quality content but costs 2× credits.
  `basic` with `include_raw_content=True` achieves similar coverage at standard cost.
- **Enrich website in Pass 2 (contact_finder)** — Possible, but website resolution is
  done in bulk here with `asyncio.gather`; doing it per-company in Pass 2 would be
  sequential and slower.
- **Hard-code a website for companies missing one** — Not reliable; `_resolve_website`
  with domain filtering gives a principled answer.

## Consequences

### Positive

- Fewer `crawl_urls()` calls → faster Pass 1 wall-clock time
- Higher website fill rate for companies discovered from news/blog sources
- `search_one` is a clean, reusable primitive for single targeted lookups
- `_DIRECTORY_DOMAINS` semantics are now clearer: they gate on Firecrawl availability,
  not on an unconditional ban

### Negative

- `include_raw_content=True` increases Tavily response payload size (mitigated by the
  `_MIN_CONTENT_WORDS` filter that discards thin content)
- `_resolve_website` adds one extra Tavily call per company without a website;
  acceptable because these are companies that passed ICP scoring and dedup

## Related

- Implementation: `src/pipeline/runner.py` (`_resolve_website`, `_pass1_discover_companies`)
- Search helper: `src/pipeline/searcher.py` (`search_one`, `search_all`)
- Crawler tiers: `adr/ADR-009-crawler-fallback.md`
- Env vars (Firecrawl): `reference/env-vars.md`
