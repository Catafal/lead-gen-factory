# Pipeline Overview

The Lead Gen Factory is a **three-pass CLI pipeline** that transforms a free-text
Ideal Customer Profile into a scored, deduplicated, email-enriched CSV of B2B leads.

## Why Three Passes

The original single-pass design tried to find companies AND named contacts from the
same sources (news, directories). Those sources contain company information but rarely
HR decision-maker names. Result: ~50% of leads had no contact.

The fix: separate the three jobs into three focused passes, each using the optimal
data source for its job:

| Pass | Job | Data source |
|------|-----|------------|
| Pass 1 | Find companies | Tavily + crawl4ai + LLM extraction |
| Pass 2 | Find the champion | LinkedIn snippets via Tavily |
| Pass 3 | Find the email | Apollo.io + Hunter.io (optional) |

## Why Fixed Stages, Not an Agent Loop

A graph-based agent loop (e.g. LangGraph) re-plans dynamically based on output
quality. This pipeline runs the same stages every time — which is intentional:

- The goal is **repeatability**, not adaptivity.
- Fixed stages are easier to debug: one stage fails, you know exactly where.
- Each stage has a defined input/output type — no hidden state.

Within each stage, items (pages, companies) are processed **in parallel** via
`asyncio.gather` bounded by a shared `asyncio.Semaphore`. The stages themselves
run sequentially (Pass 1 must complete before Pass 2 starts).

## Pass 1 — Company Discovery

Find companies that match the ICP. Sources: news, directories, job boards, Crunchbase.

```
[1] icp_parser         text → ICPInput (structured)
[2] query_generator    ICPInput → list[str] (10 company-focused queries)
[3] searcher           list[str] → list[dict] (parallel Tavily search)
[4] snippet_filter     list[dict] → list[str] (batch LLM filter, drops ~70%)
[5] crawler            list[str] → list[dict] (semaphore-limited parallel)
[6] company_extractor  page content → CompanyLead | None
                       ↑ parallel: asyncio.gather, semaphore=MAX_CONCURRENT_EXTRACTIONS
[7] within-run dedup   list[CompanyLead] → unique companies
[8] cross-run dedup    SeenTracker.filter_new() → only new companies
```

Output: `list[CompanyLead]` — business name, website, city, source URL.

## Pass 2 — Contact Discovery

For each company, find the right person to contact. Source: LinkedIn snippets via Tavily.
**No page crawling** — LinkedIn is auth-walled. Tavily snippets contain the person data directly.

```
All CompanyLeads processed concurrently (asyncio.gather, semaphore=MAX_CONCURRENT_EXTRACTIONS):
  [9]  _process_company:
         should_multi_thread → single or multi-contact path
         contact_finder      → (first, last, linkedin, tier, title) via 3-tier fallback
         icp_scorer          → (score, reason)
         merge               → list[Lead] (1-3 rows per company)
  flatten → list[Lead] in original company order
```

The 3-tier fallback tries in order:
1. **hr** — 3 parallel Tavily searches across HR naming clusters (EN + ES); single LLM call
2. **operations** — COO, VP Operations, Director de Operaciones
3. **leadership** — CEO, Founder, Director General

Contact rate target: ~90%+ (vs ~50% single-pass).

## Pass 3 — Email Enrichment (Optional)

After score filtering, attempt to fill `lead.email` for every qualified lead.
Only runs if `APOLLO_API_KEY` or `HUNTER_API_KEY` is set in `.env`.

```
[11] email_enricher  → lead.email (Apollo /people/match or search-first + Hunter fallback)
```

Two strategies selectable via `APOLLO_ENRICHER_VERSION`:

| Version | Strategy | Best for |
|---------|----------|---------|
| `v1` | Apollo `/people/match` by name → Hunter fallback | Named contacts with LinkedIn URL |
| `v2` | Apollo search by domain+role (free) → bulk_match by ID (1 credit) → Hunter fallback | All leads with website; finds right champion regardless of Pass 2 |

## Final Stage

```
[12] deduplicator  → fuzzy dedup by company name
[13] score filter  → leads with icp_fit_score >= min_score
[14] CSV output    → leads_YYYYMMDD.csv
```

## The Four Cost-Control Decisions

**Snippet pre-filter (Pass 1, Stage 4):** Tavily returns ~100 URLs per run. One
batch LLM call drops ~70% before any crawling happens — the biggest cost-saver.

**LinkedIn snippet, no crawl (Pass 2):** Tavily snippets contain
`"Name · HR Director at Company · linkedin.com/in/..."` — no profile crawl needed.
Saves rate-limiting headaches and respects LinkedIn's auth wall.

**Cross-run dedup (SeenTracker):** Companies found in previous runs are skipped
entirely in Pass 2. Tavily quota grows linearly with unique companies, not total runs.

**Pass 3 on final leads only:** Email enrichment runs only after score filtering.
API credits (Apollo, Hunter) are spent only on leads that cleared the ICP threshold —
never on low-quality leads that will be discarded anyway.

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
- Email enrichment detail: `explanation/email-enrichment.md`
- ICP parsing detail: `explanation/icp-parsing.md`
- Search strategy detail: `explanation/search-strategy.md`
- LLM extraction detail: `explanation/llm-extraction.md`
- Scoring detail: `explanation/icp-scoring.md`
- Dedup detail: `explanation/deduplication.md`
- Two-pass decision: `adr/ADR-005-two-pass-pipeline.md`
- Email enrichment decision: `adr/ADR-012-email-enrichment.md`
- Parallel extraction decision: `adr/ADR-016-parallel-extraction.md`
