# Pipeline Overview

The Lead Gen Factory is a **two-pass CLI pipeline** that transforms a free-text
Ideal Customer Profile into a scored, deduplicated CSV of B2B leads.

## Why Two Passes

The original single-pass design tried to find companies AND named contacts from the
same sources (news, directories). Those sources contain company information but rarely
HR decision-maker names. Result: ~50% of leads had no contact.

The fix: separate the two questions into two focused passes, each using the optimal
data source for its job.

## Why Sequential, Not an Agent Loop

A graph-based agent loop (e.g. LangGraph) re-plans dynamically based on output
quality. This pipeline runs the same stages every time — which is intentional:

- The goal is **repeatability**, not adaptivity.
- Sequential stages are easier to debug: one stage fails, you know exactly where.
- Each stage has a defined input/output type — no hidden state.

## Pass 1 — Company Discovery

Find companies that match the ICP. Sources: news, directories, job boards, Crunchbase.

```
[1] icp_parser         text → ICPInput (structured)
[2] query_generator    ICPInput → list[str] (10 company-focused queries)
[3] searcher           list[str] → list[dict] (parallel Tavily search)
[4] snippet_filter     list[dict] → list[str] (batch LLM filter, drops ~70%)
[5] crawler            list[str] → list[dict] (semaphore-limited parallel)
[6] company_extractor  page content → CompanyLead | None (per page)
[7] within-run dedup   list[CompanyLead] → unique companies
[8] cross-run dedup    SeenTracker.filter_new() → only new companies
```

Output: `list[CompanyLead]` — business name, website, city, source URL.

## Pass 2 — Contact Discovery

For each company, find the right person to contact. Source: LinkedIn snippets via Tavily.
**No page crawling** — LinkedIn is auth-walled. Tavily snippets contain the person data directly.

```
For each CompanyLead:
  [9]  contact_finder  → (first, last, linkedin, tier) via 3-tier fallback
  [10] icp_scorer      → (score, reason)
       merge           → Lead (company + contact + score)
```

The 3-tier fallback tries in order:
1. **hr** — ICP target roles (HR Director, Head of People...)
2. **operations** — COO, VP Operations (owns HR at this company size)
3. **leadership** — CEO, Founder (final decision maker)

Contact rate target: ~85-90% (vs ~50% single-pass).

## Final Stage

```
[11] deduplicator  → fuzzy dedup by company name
[12] score filter  → leads with icp_fit_score >= min_score
[13] CSV output    → leads_YYYYMMDD.csv
```

## The Three Cost-Control Decisions

**Snippet pre-filter (Pass 1, Stage 4):** Tavily returns ~100 URLs per run. One
batch LLM call drops ~70% before any crawling happens — the biggest cost-saver.

**LinkedIn snippet, no crawl (Pass 2):** Tavily snippets contain
`"Name · HR Director at Company · linkedin.com/in/..."` — no profile crawl needed.
Saves rate-limiting headaches and respects LinkedIn's auth wall.

**Cross-run dedup (SeenTracker):** Companies found in previous runs are skipped
entirely in Pass 2. Tavily quota grows linearly with unique companies, not total runs.

## Layer Architecture

```
main.py          CLI only — no business logic
  └── runner.py  Orchestration only — wires passes, no LLM/HTTP
        ├── agents/    LLM calls (all go through llm.py)
        ├── pipeline/  I/O calls (Tavily, crawl4ai, dedup, seen_tracker)
        └── utils/     Pure helpers (CSV write, rich display)

schemas/   Data contracts — imported by all, imports nothing
config.py  Settings singleton — no module calls os.environ directly
llm.py     Single HTTP boundary — mock this and all tests run offline
```

## Related

- Contact discovery detail: `explanation/contact-discovery.md`
- ICP parsing detail: `explanation/icp-parsing.md`
- Search strategy detail: `explanation/search-strategy.md`
- LLM extraction detail: `explanation/llm-extraction.md`
- Scoring detail: `explanation/icp-scoring.md`
- Dedup detail: `explanation/deduplication.md`
- Two-pass decision: `adr/ADR-005-two-pass-pipeline.md`
