# App Flow — Lead Gen Factory

## Overview
This is a CLI tool. No frontend. The "flow" is the pipeline execution.

---

## Flow 1: Standard Research Run

```
User runs:
  python -m src.main research --icp icp.json --output leads.csv

Step 1 — Load & Parse ICP
  └── Read --icp file (markdown) OR use --icp-text inline string
  └── LLM parses text → ICPInput (roles, size, industries, geo, signals, excludes)
  └── Display parsed ICP fields to user for confirmation
  └── [dry-run flag stops after Step 2]

Step 2 — Query Generation
  └── Send ICP to LLM
  └── LLM returns 8-12 targeted search query strings
  └── Display queries to user (rich table)
  └── [dry-run flag stops here]

Step 3 — Tavily Search (parallel)
  └── Run all queries via Tavily API concurrently (asyncio)
  └── Collect: URL + snippet + title per result
  └── Target: ~10 results per query → ~80-120 raw results

Step 4 — Snippet Pre-filter (LLM batch)
  └── Send all snippets to LLM in batches
  └── LLM classifies each: relevant / irrelevant
  └── Drop irrelevant → ~30-50 filtered URLs
  └── Display: "Filtered X → Y relevant URLs"

Step 5 — Web Crawl (crawl4ai, parallel)
  └── Crawl all filtered URLs concurrently
  └── Extract clean markdown content per page
  └── Skip failed/empty pages

Step 6 — Lead Extraction (LLM per page)
  └── For each crawled page, send to LLM
  └── LLM extracts: Business, First, Last, LinkedIn, Website, Place of Work
  └── Returns null if no lead found on page
  └── Collect all extracted leads

Step 7 — ICP Fit Scoring (LLM per lead)
  └── For each lead, score 0-10 against ICP
  └── Include reasoning string
  └── Attach score + reason to lead object

Step 8 — Deduplication
  └── Fuzzy match on Business name (threshold: 85%)
  └── Keep lead with highest ICP Fit Score on collision
  └── Display: "Removed X duplicates"

Step 9 — Filter & Output
  └── Drop leads with ICP Fit Score < min_fit_score
  └── Add Date field (today's ISO date)
  └── Sort by ICP Fit Score descending
  └── Write to CSV (--output path, default: leads_YYYYMMDD.csv)
  └── Display summary table (rich)
  └── Print: "✅ X leads saved to leads.csv"
```

---

## Flow 2: Dry Run (query inspection only)

```
User runs:
  python -m src.main research --icp icp.json --dry-run

  └── Steps 1-2 only
  └── Prints generated queries
  └── Exits — no API calls to Tavily/crawl4ai
```

---

## Flow 3: ICP Validation

```
User runs:
  python -m src.main validate-icp --icp icp.json

  └── Loads JSON
  └── Validates schema
  └── Prints: field summary + any errors
  └── Exit 0 if valid, 1 if invalid
```

---

## CLI Interface

```
lead-gen-factory
  research
    --icp PATH         Path to ICP markdown file (mutually exclusive with --icp-text)
    --icp-text TEXT    Inline ICP description string (mutually exclusive with --icp)
    --output PATH      Output CSV path (default: leads_YYYYMMDD.csv)
    --dry-run          Generate queries only, no search/crawl
    --min-score INT    Override min fit score threshold
    --verbose          Show detailed progress logs
```

---

## Error States
| Scenario                    | Behavior                                      |
|-----------------------------|-----------------------------------------------|
| Invalid ICP JSON            | Print validation errors, exit 1               |
| Tavily API error            | Retry once, then skip query, log warning      |
| crawl4ai page timeout       | Skip URL, log warning, continue               |
| LLM extraction fails        | Skip page, log warning, continue              |
| 0 leads after filtering     | Print warning: "No leads found matching ICP"  |
| Output path not writable    | Print error, exit 1                           |

---

## Terminal Output (rich)
- Progress bar during search/crawl phases
- Table of generated queries (dry-run)
- Summary table of final leads
- Color-coded ICP scores: green ≥8, yellow 6-7, red <6
