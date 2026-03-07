# Book: Lead Gen Factory — Full Understanding

> Read this book when you need to go from 0 to full understanding in one session.
> Each chapter points to one doc. Read the key takeaway before deciding to open it.

---

## Chapter 1: What Is Lead Gen Factory?

Read: `docs/pipeline/explanation/pipeline-overview.md`

**Key takeaway:** A 9-stage sequential CLI pipeline. Free-text ICP goes in,
scored CSV of B2B leads comes out. ~44 LLM calls, ~5 minutes per run. No database,
no frontend, no agent loop — intentionally simple.

---

## Chapter 2: The Input — ICP Files

Read: `docs/pipeline/explanation/icp-parsing.md`

**Key takeaway:** The ICP is plain English markdown. The LLM parses it into a
structured `ICPInput` model once at startup. Raw text is kept alongside parsed
fields so downstream prompts retain full nuance.

---

## Chapter 3: Search — Turning ICP into Queries

Read: `docs/pipeline/explanation/search-strategy.md`

**Key takeaway:** Query quality is 90% of lead quality. The query generator
produces 10 diverse queries targeting LinkedIn, Crunchbase, news, and job boards.
A snippet pre-filter then drops ~70% of results in a single batch LLM call before
crawling begins — this is the main cost-control mechanism.

---

## Chapter 4: LLM Extraction — From Pages to Leads

Read: `docs/pipeline/explanation/llm-extraction.md`

**Key takeaway:** All LLM calls go through one function in `src/llm.py`. Mock that
function and the entire pipeline tests offline. Default provider: OpenRouter with
`google/gemini-2.0-flash-001`. Pages are truncated to 8,000 chars before extraction.

---

## Chapter 5: Scoring ICP Fit

Read: `docs/pipeline/explanation/icp-scoring.md`

**Key takeaway:** Extraction and scoring are separate agents on purpose. Scoring
uses a 0–10 scale with a prose reason. Leads below `min_fit_score` (default 6)
are dropped before output. Scoring failures return `(0, "Scoring failed")` — never crash.

---

## Chapter 6: Deduplication

Read: `docs/pipeline/explanation/deduplication.md`

**Key takeaway:** Pure Python fuzzy match — `max(token_sort_ratio, partial_ratio) >= 85`
on company name. No LLM. On collision, keep the higher-scored lead. The two ratios
cover word order variants and abbreviation variants ("Corp" / "Corporation").

---

## Chapter 7: The Lead Schema

Read: `docs/pipeline/reference/lead-schema.md`

**Key takeaway:** 12 fields. `business`, `date`, `icp_fit_score`, `icp_fit_reason`,
`source_url` are always populated. `email` and `phone` are intentionally `None` in
MVP — schema already supports them for future enrichment.

---

## Chapter 8: Key Decisions (ADRs)

Read in order:
- `docs/pipeline/adr/ADR-001-openrouter.md` — why OpenRouter
- `docs/pipeline/adr/ADR-002-markdown-icp.md` — why free-text ICP
- `docs/pipeline/adr/ADR-003-csv-output.md` — why CSV not database
- `docs/pipeline/adr/ADR-004-fuzzy-dedup.md` — why fuzzy not LLM dedup

**Key takeaway:** Every decision optimises for simplicity and replaceability.
OpenRouter = swap models via env var. Markdown ICP = no schema to maintain.
CSV = no infra. Fuzzy dedup = zero API cost.

---

## What's NOT in This Book

- Step-by-step instructions → `docs/pipeline/tutorials/first-run.md`
- Task-specific how-tos → `docs/pipeline/how-to/`
- Exact flags, env vars, schema → `docs/pipeline/reference/`
