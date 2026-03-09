# ADR-014: Firecrawl Search as Tavily Rate-Limit Fallback

## Status

Accepted

## Context

Tavily returns HTTP 432 when the per-minute rate limit is exceeded (distinct from
monthly quota exhaustion). During heavy test sessions — multiple full pipeline runs
plus isolated tests in quick succession — all Tavily calls start returning 432,
halting both Pass 1 (company discovery) and Pass 2 (contact search).

Firecrawl was already in the pipeline as the third-tier **crawl** fallback
(when crawl4ai and Scrapling both fail to extract page content). What was not
initially obvious: Firecrawl also has a `POST /v2/search` endpoint that runs a
web search and returns title, description, and URL for each result — the same
information structure as Tavily.

Key differences between Firecrawl search and Tavily:

| | Tavily | Firecrawl |
|--|--------|-----------|
| Snippet field name | `content` | `description` |
| Inline page content | `raw_content` (optional) | `scrapeOptions` (optional, costs extra) |
| LinkedIn indexing | Yes | Yes (via Google/Bing) |
| Rate limits | Separate from crawl quota | Same key as crawl fallback |

## Decision

Add `_search_firecrawl()` as a silent fallback in `searcher.py`:

- Both `search_all` (Pass 1) and `search_one` (Pass 2) catch 432 exceptions.
- If `FIRECRAWL_API_KEY` is configured, the same query is retried against
  Firecrawl `/v2/search`.
- Results are normalized: `description → content` so all downstream code
  (contact_finder, snippet_filter) reads the same field without changes.
- If `FIRECRAWL_API_KEY` is empty, behaviour is unchanged: 432 → empty results
  + warning log.

`contact_finder.py` snippet formatting extended to also check `description` as
a third fallback key (`content → snippet → description`) for any Firecrawl
results that reach it with the original key intact.

## Consequences

**Positive:**
- Zero config changes needed — `FIRECRAWL_API_KEY` already existed in config
- All callers are unaffected — same result shape regardless of which provider served it
- No new dependencies — `httpx` was already in `requirements.txt`
- Transparent in logs: `"Tavily 432 on '...' — falling back to Firecrawl search."`

**Negative:**
- Firecrawl search uses the same API key quota as Firecrawl crawl fallback
  (Pass 1 third-tier). Heavy use of one affects the other.
- `raw_content` (inline page text) is not fetched in the Firecrawl fallback
  path — Tavily's `include_raw_content=True` has no equivalent without paying
  per-scrape cost. Pages that would have been served inline now go through crawl.
- Firecrawl LinkedIn snippet quality may differ from Tavily for Pass 2
  contact searches — if snippets are less structured, LLM extraction quality
  may drop slightly.

## Related

- Search strategy explanation: `explanation/search-strategy.md`
- Crawler fallback decision: `adr/ADR-009-crawler-fallback.md`
- Env vars: `reference/env-vars.md`
- Implementation: `src/pipeline/searcher.py`
