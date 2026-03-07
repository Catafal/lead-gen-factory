# Pipeline — Documentation Hub

A headless CLI pipeline: free-text ICP → web search → LLM extraction → scored CSV.
9 sequential stages, ~44 LLM calls per run, ~5 minutes end-to-end.

## What's in This Section

| Subfolder | What it contains |
|---|---|
| `tutorials/` | First run from zero to a working CSV |
| `how-to/` | Task guides: run, write ICP, change model, add source |
| `reference/` | Exact specs: lead schema, CLI flags, env vars, ICP format |
| `explanation/` | Why it works the way it does |
| `adr/` | Permanent log of architectural decisions |

## Pipeline at a Glance

```
ICP text (--icp file or --icp-text "...")
  │
  [1] icp_parser      → ICPInput (structured)
  [2] query_generator → 10 search queries
  [3] searcher        → ~100 raw results (Tavily, parallel)
  [4] snippet_filter  → ~30 relevant URLs (1 batch LLM call)
  [5] crawler         → page markdown (crawl4ai, parallel)
  [6] lead_extractor  → Lead | None (per page)
  [7] icp_scorer      → score 0-10 + reason (per lead)
  [8] deduplicator    → unique leads (fuzzy match, pure Python)
  [9] filter + sort   → leads with score ≥ min_fit_score
  │
  leads_YYYYMMDD.csv
```

## Navigation Map
Goal-based routes: `NAVIGATION_MAP.md`

## Key Links
- Full linear reading path: `docs/books/lead-gen-factory.md`
- All docs as graph: `docs/graph/catalog.yaml`
- Start here: `tutorials/first-run.md`
