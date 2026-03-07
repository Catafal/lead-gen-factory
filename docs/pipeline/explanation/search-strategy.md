# Search Strategy

## The Core Insight

**Query quality is 90% of lead quality.** A poorly constructed query returns
irrelevant pages regardless of how good the crawler or extractor is. The query
generator is the most important agent in the pipeline.

## How Queries Are Generated

The query generator receives the full `ICPInput` and asks the LLM to produce 10
diverse queries targeting different source types:

| Source type | Example query |
|---|---|
| LinkedIn profiles | `site:linkedin.com "HR Director" Spain tech startup 50-500 employees` |
| LinkedIn company pages | `site:linkedin.com/company Barcelona SaaS "Head of People"` |
| Company directories | `site:crunchbase.com Spain startup Series A 2025 technology` |
| Job boards (as signal) | `"L&D Manager" OR "formación interna" Spain technology empresa` |
| Industry news | `Spain fintech scaleup "digital transformation" upskilling 2025` |

Queries mix English and Spanish because the target geography (Spain) produces
better results in both languages.

## The Snippet Pre-Filter

Tavily returns ~100 results (10 per query × 10 queries). Crawling all of them is
wasteful — most are irrelevant articles, aggregator pages, or wrong-industry hits.

The snippet filter sends **all snippets in a single LLM batch call** and receives
a list of relevant indices. This reduces ~100 URLs to ~30 before crawling begins,
saving roughly 70% of crawl4ai time and quota.

## Tavily Settings

```python
search_depth="basic"       # faster and cheaper than "advanced"
include_raw_content=False  # snippets only — full content comes from crawl4ai
max_results=10             # configurable via MAX_SEARCH_RESULTS in .env
```

## Related
- How to add a new search source: `how-to/add-search-source.md`
- Query generator code: `src/agents/query_generator.py`
- Snippet filter code: `src/agents/snippet_filter.py`
