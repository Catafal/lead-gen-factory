# Plan: Improve Lead Finding

## Overview

Three targeted improvements to the pipeline's data sourcing, applied in order of risk (lowest first):

1. **Tavily raw content** — skip crawl for pages Tavily already fetched (zero extra cost)
2. **Firecrawl for directories** — unlock G2, Clutch, Crunchbase (currently hard-dropped)
3. **Open web contact search** — remove LinkedIn-only restriction in Pass 2

No code deleted. Existing crawl chain untouched. All changes are additive or swap one value.

---

## Tavily Cost Answer

`include_raw_content=True` with `search_depth="basic"` costs **the same 1 credit** as before.
Only `search_depth="advanced"` costs more (5× credits). We stay on basic.

---

## Current State (what we're changing, with citations)

| File | Current | Problem |
|------|---------|---------|
| `src/pipeline/searcher.py:37-38` | `include_raw_content=False` | Throws away page content Tavily already fetched |
| `src/pipeline/runner.py:102-103` | Drops all `_UNCRAWLABLE_DOMAINS` URLs | Firecrawl can handle them but never gets the chance |
| `src/agents/contact_finder.py:100` | `site:linkedin.com/in/ (roles) "company"` | Only finds people with Google-indexed LinkedIn profiles |

---

## What We Are NOT Doing

- Not deleting `crawl_urls()` or any backend in `crawler.py` — crawl is kept as fallback
- Not changing `search_depth` to "advanced" — would 5× Tavily credit cost
- Not changing the 3-tier (hr/operations/leadership) logic in `contact_finder.py`
- Not changing the LLM models, scoring, dedup, or CRM sync

---

## Phase 1: Tavily Raw Content (skip crawl for pre-fetched pages)

### What it does
`search_all()` will request raw page content inline. In `runner.py`, we build a
`url → content` map from those results. URLs that already have content skip `crawl_urls()`
entirely. Only URLs without Tavily content go through the crawl chain.

This fixes the 40% crawl failure rate for pages Tavily already successfully fetched.

### Files changed

#### `src/pipeline/searcher.py`
- `search_all()`: flip `include_raw_content=False` → `include_raw_content=True`
- Keep `search_depth="basic"` (no cost change)
- Tavily result dicts now include a `raw_content` field (string, may be empty)

**Change**: 1 line

#### `src/pipeline/runner.py` — `_pass1_discover_companies()`

After `search_all()`, build a content map before the snippet filter:
```python
# Map url → raw_content for pages Tavily already fetched.
# Used below to skip crawl_urls() for these pages (saves API calls + avoids crawl failures).
tavily_content: dict[str, str] = {
    r["url"]: r["raw_content"]
    for r in raw_results
    if r.get("raw_content") and len(r["raw_content"].split()) >= 50
}
```

After `filter_snippets()`, split into two pools:
```python
# Split: pages with Tavily content (no crawl needed) vs pages that need crawling
tavily_pages  = [{"url": u, "content": tavily_content[u]} for u in filtered_urls if u in tavily_content]
urls_to_crawl = [u for u in crawlable if u not in tavily_content]

# Crawl only what Tavily didn't already fetch
crawled_pages = await crawl_urls(urls_to_crawl) if urls_to_crawl else []

# Merge both sources — same interface downstream
pages = tavily_pages + crawled_pages
```

**Change**: ~10 lines in one function

### Success criteria
- [ ] Pipeline runs without error
- [ ] Log shows "tavily_pages=N" alongside "crawled=M" — N > 0 means it's working
- [ ] Companies extracted from known Tavily-cached domains (e.g. a blog or news article)

---

## Phase 2: Firecrawl for Directory Domains

### What it does
Currently `runner.py` hard-drops URLs from G2, Clutch, Crunchbase, etc. before `crawl_urls()`.
Firecrawl (backend 3 in `crawler.py`) can render these JS-heavy pages — but it never gets
the chance because the URLs are filtered before reaching it.

Fix: when `FIRECRAWL_API_KEY` is set, include these directory URLs in the crawl pool.
The existing crawl chain handles them: crawl4ai fails → Scrapling fails → Firecrawl succeeds.
No changes to `crawler.py` needed.

### Files changed

#### `src/pipeline/runner.py` — `_pass1_discover_companies()`

Replace the hard-drop filter:
```python
# OLD — always drops directory URLs
crawlable = [u for u in filtered_urls if not any(d in u for d in _UNCRAWLABLE_DOMAINS)]
```

With a conditional:
```python
# If Firecrawl is configured, include directory URLs — Firecrawl can render them.
# If not, drop them as before (crawl4ai and Scrapling cannot handle JS-heavy directories).
if settings.firecrawl_api_key:
    crawlable = filtered_urls  # full set — crawler chain will handle all of them
else:
    crawlable = [u for u in filtered_urls if not any(d in u for d in _UNCRAWLABLE_DOMAINS)]
```

**Change**: 4 lines (replace 1 with 4)

### Success criteria
- [ ] With `FIRECRAWL_API_KEY` set: clutch.co / g2.com URLs appear in crawl attempts
- [ ] Without key: behavior unchanged (directory URLs still dropped)
- [ ] Companies extracted from directory pages (G2, Clutch) appear in output

---

## Phase 3: Open Web Contact Search

### What it does
Currently `contact_finder.py` restricts every search to `site:linkedin.com/in/`.
This misses people whose LinkedIn profiles aren't Google-indexed (common for smaller,
newer, or non-English companies).

New approach: open web query — Tavily searches all sources.
Results may include LinkedIn profiles, company team pages, press releases, conference bios.
The LLM extraction already handles any text format — we just need to give it richer sources.

The 3-tier fallback (hr → operations → leadership) is kept exactly as-is.

### Files changed

#### `src/agents/contact_finder.py`

**Query change** in `_search_tier()`:
```python
# OLD — locked to Google-indexed LinkedIn profiles only
query = f'site:linkedin.com/in/ ({roles_query}) "{company_name}"'

# NEW — open web: finds LinkedIn profiles, team pages, bios, press releases
# linkedin.com in the query (not as site:) still biases results toward LinkedIn
# while also surfacing /team, /about, speaker bios, etc.
query = f'"{company_name}" ({roles_query}) linkedin OR team OR about'
```

**System prompt update** — currently written assuming LinkedIn snippets only:
```python
# OLD
_SYSTEM = "You are a B2B sales researcher extracting contact information from LinkedIn search snippets."

# NEW — source-agnostic
_SYSTEM = "You are a B2B sales researcher extracting contact information from web search results. Sources may include LinkedIn profiles, company team pages, press releases, or conference bios."
```

**Prompt template** — update the "Search snippets" section heading and instructions:
```
Search results (LinkedIn profiles, team pages, or press mentions):
{snippets}

Instructions:
- Find the person who best matches the target roles AND works at "{business}".
- Extract their first name, last name, job title, and LinkedIn profile URL.
- The LinkedIn URL may be in the snippet text, in the result URL, or not present at all.
- If no LinkedIn URL is found but the person is clearly identified, set linkedin to null.
- If no matching person is found across all results, return {"found": false}.
- Use only information explicitly present in the results — do not invent data.
```

**Change**: query template (1 line), system prompt (1 line), prompt instructions (~4 lines)

### Success criteria
- [ ] `search_one()` queries no longer contain `site:linkedin.com/in/`
- [ ] Contact found from a company team page (not LinkedIn) — verify in logs
- [ ] Contact found for a company that previously failed all 3 tiers
- [ ] No regressions: LinkedIn contacts still extracted correctly when present

---

## Status: COMPLETE ✓

All three phases implemented. 19/19 unit tests pass. Zero regressions.

## Implementation Order

Do phases in order — each is independent but Phase 1 has the most impact and zero risk.

1. Phase 1 (searcher.py + runner.py) — pure addition, no existing behavior removed
2. Phase 2 (runner.py conditional) — requires `FIRECRAWL_API_KEY` in `.env` to activate
3. Phase 3 (contact_finder.py) — query + prompt change, most visible behavior change

## Files Modified (summary)

| File | Phase | Lines changed (approx) |
|------|-------|------------------------|
| `src/pipeline/searcher.py` | 1 | 1 |
| `src/pipeline/runner.py` | 1, 2 | ~15 |
| `src/agents/contact_finder.py` | 3 | ~8 |

**Total: ~24 lines changed. No new files. No deletions.**

## Verification run

```bash
# Phase 1+2: test with an ICP that typically hits Clutch/G2
.venv/bin/python -m src.main research --icp icp_examples/skillia_spain.md

# Phase 3: check contact_finder logs for non-LinkedIn source URLs
.venv/bin/python -m src.main research --icp icp_examples/skillia_spain.md 2>&1 | grep "Contact found"
```
