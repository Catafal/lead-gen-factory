# Deduplication

## Why Dedup Is Needed

Multiple search queries frequently surface the same company from different angles
(e.g. a LinkedIn company page, a Crunchbase entry, and a news article all about
"TechCorp SL"). Without dedup, the CSV would contain multiple rows for the same
company with slightly different data.

## The Algorithm

```python
# For each new lead, compare against all accepted leads:
similarity = max(
    fuzz.token_sort_ratio(a, b),  # handles word order: "Acme Corp" vs "Corp Acme"
    fuzz.partial_ratio(a, b),     # handles abbreviations: "Corp" inside "Corporation"
)
if similarity >= 85:
    # Duplicate — keep the lead with the higher icp_fit_score
```

Using `max()` of both ratios covers two common real-world cases:
- **Word order variants**: "Factorial HR" vs "HR Factorial"
- **Abbreviation variants**: "Acme Corporation" vs "Acme Corp"

## Why 85% Threshold

- Below 80%: false positives appear ("Banco Santander" and "Santander Bank" are
  different enough entities that merging them loses information).
- Above 90%: too strict — "TechCorp S.L." and "TechCorp SL" would not merge.
- 85% is the sweet spot for Spanish company names with legal suffixes (SL, SA, SLU).

## Why Not LLM-Based Dedup

A pure function (no LLM, no I/O) is:
- Deterministic — same input always produces same output
- Fast — microseconds vs seconds per comparison
- Testable — no mocking required
- Free — no API calls

LLM dedup would improve accuracy for edge cases but adds latency and cost for
marginal gain at this scale.

## Cross-Run Deduplication (SeenTracker)

The within-run deduplicator only removes duplicates within a single pipeline run.
Without cross-run dedup, every run re-discovers the same companies and spends
Pass 2 contact-searching for them again — wasting Tavily quota.

`SeenTracker` (`src/pipeline/seen_tracker.py`) persists company names across runs:

1. **On startup**: loads `seen_companies.json` from the project root.
2. **After Pass 1**: filters out companies already in the file (`filter_new()`).
3. **After final leads**: appends new companies to the file (`add_and_save()`).

Uses the same fuzzy matching threshold (85) as the within-run deduplicator, so
"Acme Corp" seen last week correctly blocks "Acme Corporation" found today.

To reset (start fresh): delete `seen_companies.json`. The pipeline recreates it.

File path is configurable via `SEEN_COMPANIES_PATH` env var.

## Related
- Dedup code: `src/pipeline/deduplicator.py`
- Cross-run dedup code: `src/pipeline/seen_tracker.py`
- Decision record: `adr/ADR-004-fuzzy-dedup.md`
- Cross-run dedup decision: `adr/ADR-007-cross-run-dedup.md`
- Reset guide: `how-to/reset-seen-companies.md`
