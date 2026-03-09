# ADR-015: Pipeline Efficiency Pass — News Enrichment Scope + Shared Email Utilities

## Status
Accepted

## Context

Two independent inefficiencies were identified during a pipeline audit:

**1 — Wasted Tavily quota on 500+ companies**

Pass 1 ends by enriching every discovered company with a news/activity snippet (one
Tavily search per company, all in parallel). The intent is to give the ICP scorer recent
context (funding rounds, hiring signals, expansion news).

However, Pass 2 already splits companies into `large_companies` (500+, bypass scoring)
and `normal_companies` (go to ICP scorer). This split happened *after* news enrichment,
meaning every large company consumed a Tavily credit for context the scorer never read.
In a typical Spain SMB-focused run this wastes 2–5 searches per execution; over daily
automated runs this compounds into meaningful monthly quota erosion.

**2 — Duplicated Hunter + domain-extraction logic across two enricher files**

`email_enricher.py` (Apollo v1, match-by-name) and `email_enricher_v2.py`
(Apollo v2, search-first) each contained private copies of two identical helpers:

- `_extract_domain(website)` — strip URL to bare domain for API lookups
- `_try_hunter(lead, client)` — Hunter.io fallback email finder

The copies had drifted slightly (v2 added better null guards and an earlier bailout for
nameless leads). A bug fix or behaviour change in one copy would not propagate to the
other — a clear DRY / SRP violation.

**3 — Dead legacy file (`lead_extractor.py`) adding cognitive overhead**

`src/agents/lead_extractor.py` was the original single-pass extractor (company + contact
in one LLM call). The two-pass refactor (ADR-005) replaced it with `extract_company`
and `find_contact`. The file was never removed — it was not imported by any production
code, but appeared in the project tree and had tests, creating confusion about whether
it was still in use.

## Decision

**1.** Move the `large_companies / normal_companies` split **before** news enrichment in
`run_pipeline()`. `_enrich_news()` is then called only for `normal_companies` — the
subset that will actually reach the ICP scorer.

**2.** Create `src/agents/email_utils.py` as the single, canonical source for
`extract_domain` and `try_hunter`. Both enrichers import from this shared module.
The canonical implementation takes the best guards from both previous versions
(None-safe domain extraction from v2, name guard before Hunter from v2).

**3.** Delete `src/agents/lead_extractor.py` and its test block. The two-pass
architecture has been stable since ADR-005 — no code path reaches this file.

## Alternatives Considered

**For (1):**
- **Lazy enrichment** (only enrich on demand during scoring): adds complexity to the
  scorer and breaks the clean batch-then-process order. Rejected — a 3-line reorder
  achieves the same result with zero added complexity.

**For (2):**
- **Have v1 import from v2 (or vice versa)**: creates a directional dependency between
  two sibling modules with different strategies. Rejected — neither enricher should
  depend on the other. A neutral shared module is the correct SRP boundary.
- **Keep the duplication**: the two files will continue to drift. The v2 null guard bug
  already diverged. Rejected.

**For (3):**
- **Keep but mark deprecated with a comment**: leaves dead code in the tree, which
  search tools and new developers still encounter. Rejected — unused code is best
  deleted; git history preserves it if ever needed.

## Consequences

### Positive
- **Tavily quota**: news enrichment no longer fires for large companies that will never
  be scored. Estimated saving: 2–5 searches per run, multiplied by run frequency.
- **DRY**: a single `email_utils.py` is the authoritative source for domain extraction
  and Hunter fallback. Future changes to Hunter API or domain parsing logic are made
  once.
- **Clarity**: `lead_extractor.py` no longer appears in the file tree or test output,
  removing the question "is this used?".
- **Zero behaviour change** on the hot path: normal companies are enriched identically
  to before; email enrichment output is byte-identical.

### Negative
- The 500+ company split now happens earlier in `run_pipeline()`, which means the
  `_p(f"... large companies ...")` log line appears before the news enrichment log.
  Log ordering differs from previous runs — minor traceability change.
- Removing `lead_extractor.py` means its 3 unit tests are gone. The two-pass
  extractors (`company_extractor`, `contact_finder`) have their own tests; no coverage
  gap is created.

## Related

- [ADR-005 — Two-pass pipeline](ADR-005-two-pass-pipeline.md) — established
  the large/normal company split that this ADR depends on
- [ADR-012 — Email enrichment](ADR-012-email-enrichment.md) — introduced the two
  enricher strategies whose shared code is now deduplicated
- Explanation: [`email-enrichment.md`](../explanation/email-enrichment.md) — update
  to note `extract_domain` / `try_hunter` now live in `email_utils.py`
