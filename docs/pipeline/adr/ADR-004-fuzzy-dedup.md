# ADR-004: Fuzzy String Matching for Deduplication (Not LLM)

## Status
Accepted

## Context
Multiple search queries frequently surface the same company. "Factorial HR" may
appear from a LinkedIn page, a Crunchbase entry, and a news article in the same
run. We need to collapse these into one lead.

## Decision
Use `thefuzz` (Python fuzzy string matching) with `max(token_sort_ratio, partial_ratio) >= 85`
on the `business` field. On collision, keep the lead with the higher `icp_fit_score`.

## Alternatives Considered
- **Exact string match**: Fast but brittle — "Acme Corp" and "Acme Corporation"
  would not merge. Spanish legal suffixes (SL, SA, SLU) make this worse.
- **LLM-based dedup**: Highest accuracy but adds API calls, latency, and cost.
  For ~20 leads per run, this is significant overhead for marginal gain.
- **URL-based dedup**: URLs for the same company often differ
  (`linkedin.com/company/acme` vs `acme.com` vs `crunchbase.com/acme`).

## Consequences

### Positive
- Pure Python function — deterministic, zero latency, no API cost
- Handles the most common real-world cases (word order, abbreviations, legal suffixes)
- Trivially testable without mocking

### Negative
- Threshold is a heuristic — edge cases exist (e.g. "Tech Company SA" and
  "Tech Corp SA" score ~81 and may incorrectly merge)
- Only deduplicates within a single run — cross-run dedup requires a persistent store

## Why `max()` of Two Ratios

- `token_sort_ratio`: handles word order differences ("Acme Corp" vs "Corp Acme")
- `partial_ratio`: handles substring matches ("Corp" inside "Corporation")
- Neither alone handles both cases — `max()` covers the union

## Related
- Deduplication explanation: `explanation/deduplication.md`
- Dedup code: `src/pipeline/deduplicator.py`
