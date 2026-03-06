# Pipeline Overview

The Lead Gen Factory is a **sequential CLI pipeline** that transforms a free-text
Ideal Customer Profile into a scored, deduplicated CSV of B2B leads.

## Why Sequential, Not an Agent Loop

A graph-based agent loop (e.g. LangGraph) re-plans dynamically based on output
quality. This pipeline runs the same 9 stages every time — which is intentional:

- The goal is **repeatability**, not adaptivity.
- Sequential stages are easier to debug: one stage fails, you know exactly where.
- Each stage has a defined input/output type — no hidden state.

## The 9 Stages

```
[1] icp_parser        text → ICPInput (structured)
[2] query_generator   ICPInput → list[str] (10 queries)
[3] searcher          list[str] → list[dict] (raw results from Tavily)
[4] snippet_filter    list[dict] → list[str] (relevant URLs only)
[5] crawler           list[str] → list[dict] (page markdown content)
[6] lead_extractor    page content → Lead | None (per page)
[7] icp_scorer        Lead → (score, reason) (per lead)
[8] deduplicator      list[Lead] → list[Lead] (fuzzy dedup)
[9] filter + sort     list[Lead] → final CSV
```

## The Two Cost-Control Decisions

**Snippet pre-filter (Stage 4):** Tavily returns ~100 URLs per run. Crawling all
of them wastes time and API quota. Stage 4 sends all snippets to the LLM in a
single batch call and drops ~70% as irrelevant before crawling begins.

**Sequential LLM calls (Stages 6–7):** Extraction and scoring are done one lead
at a time rather than in parallel. This avoids hitting OpenRouter rate limits on
runs with many leads.

## Layer Architecture

```
main.py          CLI only — no business logic
  └── runner.py  Orchestration only — wires stages, no LLM/HTTP
        ├── agents/    LLM calls (all go through llm.py)
        ├── pipeline/  I/O calls (Tavily, crawl4ai, dedup)
        └── utils/     Pure helpers (CSV write, rich display)

schemas/   Data contracts — imported by all, imports nothing
config.py  Settings singleton — no module calls os.environ directly
llm.py     Single HTTP boundary — mock this and all tests run offline
```

## Related
- ICP parsing detail: `explanation/icp-parsing.md`
- Search strategy detail: `explanation/search-strategy.md`
- LLM extraction detail: `explanation/llm-extraction.md`
- Scoring detail: `explanation/icp-scoring.md`
- Dedup detail: `explanation/deduplication.md`
