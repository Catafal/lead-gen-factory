# Pipeline Architecture

**Date:** 2026-03-06  
**Status:** Active  
**Tags:** `architecture`, `pipeline`, `orchestration`

## Summary

Lead Gen Factory uses a **linear, 8-stage pipeline** architecture: each stage receives the output of the previous one and produces input for the next. The pipeline is orchestrated by a single `runner.py` file in the `pipeline/` layer.

## Stages

1. **ICP Parsing** — Free-text markdown → structured `ICPInput` Pydantic model
2. **Query Generation** — ICPInput → 8–12 diverse search queries
3. **Web Search** — Queries → raw URL+snippet results (Tavily, async)
4. **Snippet Pre-filter** — Raw results → relevant URLs only (LLM heuristic)
5. **Web Crawl** — Filtered URLs → full page markdown content (crawl4ai, async)
6. **Lead Extraction** — Page content → structured `LeadSchema` (LLM JSON mode)
7. **ICP Scoring** — Lead + ICP → score 0–10 + reasoning
8. **Deduplication** — Fuzzy company name match → unique leads

## Why Linear (Not Graph)

- The pipeline is inherently sequential — each stage depends on the previous one.
- No branching, merging, or retry-loops needed for MVP.
- Keeps the codebase simple and debuggable.
- If we ever need conditional paths (e.g., "enrich email if found"), we can move to a DAG later.

## Async Strategy

- Stages 3 (search) and 5 (crawl) run their tasks concurrently via `asyncio.gather`.
- Concurrency is capped by `MAX_CONCURRENT_CRAWLS` in config.
- All other stages are sequential (LLM calls are I/O-bound but serialized to avoid rate limits).
