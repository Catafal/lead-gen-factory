# ADR-007: Cross-Run Company Deduplication (SeenTracker)

**Status:** Accepted
**Date:** 2026-03-07

## Context

Without cross-run tracking, every pipeline run re-discovers the same companies
and re-runs Pass 2 contact search for them. This wastes:
- Tavily API quota (3 search calls per company per tier in Pass 2)
- LLM calls (one per contact search attempt)
- Time (Pass 2 is sequential)

Weekly runs on the same market would re-process the same ~20 companies each time,
paying the full Pass 2 cost for no new information.

## Decision

Implement `SeenTracker` — a JSON-backed persistent store of company names.

**Flow:**
1. On pipeline start: load `seen_companies.json` from disk
2. After Pass 1: filter out companies already in the file (`filter_new()`)
3. After final leads are produced: append new companies (`add_and_save()`)

**Matching**: uses the same fuzzy threshold (85) and same two ratios
(`token_sort_ratio`, `partial_ratio`) as the within-run deduplicator. This ensures
consistent "same company" semantics across both dedup layers.

**File format**: plain JSON array of lowercased company names. Human-readable,
easily editable, trivial to reset (just delete the file).

## Alternatives Considered

**Database (SQLite)**: more powerful but overkill — we only need name lookup, not
queries. JSON is readable, portable, and diff-able in git.

**Hash-based exact match**: faster but would miss "TechCorp SL" vs "TechCorp S.L."
— the same fuzzy logic is the right choice for company name normalization.

**No persistence, rely on output CSV diff**: requires parsing previous CSVs and
comparing — more complex, error-prone, and doesn't integrate cleanly into the pipeline.

## Consequences

**Positive:**
- Tavily/LLM cost grows with unique companies discovered, not total runs
- Progressive discovery: each run builds on previous runs
- File is inspectable/editable without code changes

**Negative:**
- A company that has a new HR hire won't be re-researched automatically
- Corrupt or accidentally deleted file requires restarting from scratch for that run
  (handled gracefully — tracker starts fresh on file error)

**Operational note**: to re-research all companies, delete `seen_companies.json`.
To re-research one company, remove its entry manually from the JSON array.

## Related

- `src/pipeline/seen_tracker.py` — `SeenTracker` class
- `reference/env-vars.md` — `SEEN_COMPANIES_PATH` variable
- `how-to/reset-seen-companies.md` — operational guide
- `explanation/deduplication.md` — both dedup layers explained
