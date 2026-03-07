# ADR-005: Two-Pass Pipeline Architecture

**Status:** Accepted
**Date:** 2026-03-07

## Context

The original single-pass pipeline (ICP → queries → crawl → extract Lead) produced
~50% of leads without named contacts. Root cause analysis:

1. Company-discovery sources (news articles, directories, Crunchbase) contain
   company information but rarely HR decision-maker names.
2. LinkedIn profile pages (`/in/`) are auth-walled — crawl4ai cannot access them.
3. Attempting to extract company + person in one pass from the same sources meant
   either finding companies (no person) or finding people (no company context).

## Decision

Split the pipeline into two focused passes:

**Pass 1 — Company Discovery**: use Tavily + crawl4ai to identify companies that
match the ICP. Extract company-level data only (`CompanyLead` schema). No attempt
to find named contacts.

**Pass 2 — Contact Discovery**: for each company, run a targeted LinkedIn snippet
search via Tavily (`site:linkedin.com/in/ "Role" "CompanyName"`). Extract person
data from the snippet text — no page crawl needed. LinkedIn snippets look like:
`"Ana García · HR Director at TechCorp SL · linkedin.com/in/anagarcia"`.

## Consequences

**Positive:**
- Contact rate target: ~85-90% (vs ~50% single-pass)
- Each pass uses the optimal data source for its job
- Simpler extraction prompts: company_extractor asks only about companies;
  contact_finder asks only about people
- Intermediate `CompanyLead` schema makes the pipeline state explicit

**Negative:**
- More Tavily API calls per run (Pass 1 + Pass 2 combined vs. Pass 1 only)
- Longer run time (sequential per-company contact search)
- Two extraction agents to maintain instead of one

**Neutral:**
- `lead_extractor.py` is retained for backward compatibility but is no longer
  used by the main runner

## Alternatives Considered

**Keep single-pass, improve prompts**: tried. The limitation is the data source,
not the extraction quality. Company directories simply don't contain HR names.

**Crawl LinkedIn company pages**: tried. Redirects to auth wall. Would require
browser automation with authentication — out of scope for MVP.

## Related

- `src/pipeline/runner.py` — orchestrates both passes
- `src/schemas/company.py` — `CompanyLead` intermediate schema
- `explanation/pipeline-overview.md`
- `explanation/contact-discovery.md`
