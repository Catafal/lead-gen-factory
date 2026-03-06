# Decision: Fuzzy String Matching for Deduplication

**Date:** 2026-03-06  
**Status:** Accepted  
**Tags:** `decision`, `dedup`, `thefuzz`

## Context

The pipeline can extract the same company from multiple URLs with slightly different names (e.g., "Acme Corp", "Acme Corporation", "ACME Corp."). We need deduplication.

## Decision

**Use fuzzy string matching on the `business` field** via `thefuzz` library with a **similarity threshold of 85%**. On collision, keep the lead with the higher ICP Fit Score.

## Rationale

1. **Exact match fails** — Company names vary across sources (abbreviations, casing, punctuation).
2. **LLM-based dedup is overkill** — An extra LLM call per pair is expensive for a simple name comparison.
3. **thefuzz is battle-tested** — Uses Levenshtein distance, widely used for this exact purpose.
4. **85% threshold** — Empirically good balance: catches "Acme Corp" ≈ "Acme Corporation" but doesn't false-positive "Acme Corp" ≈ "Ajax Corp".

## Trade-offs

- **False negatives** — Very different spellings of the same company won't match (e.g., "IBM" vs "International Business Machines"). Acceptable for MVP.
- **O(n²)** — Comparing all pairs. Fine for <200 leads. Would need optimization (bucketing, hashing) at scale.
