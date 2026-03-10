# ADR-018: Module-level singleton for per-run API credit tracking

## Status
Accepted

## Context

Users of the free tiers of Tavily (1,000 searches/month), Apollo (50 credits/month),
and Hunter (25 credits/month) had no visibility into how many credits a pipeline run
consumed. After a run they could only check each dashboard individually, with no
per-run breakdown tied to a specific ICP.

The challenge: credit-consuming calls happen deep inside nested async functions
(`search_all`, `search_one` in `searcher.py`; `_try_apollo` in two enricher files;
`try_hunter` in `email_utils.py`). Passing a shared counter object through every
function signature would require changes to six files with cascading ripple effects
and would couple previously independent modules.

## Decision

Use a **module-level singleton** in a new `src/pipeline/stats.py` module.

```python
@dataclass
class RunStats:
    tavily_searches: int = 0
    apollo_credits: int = 0
    hunter_credits: int = 0

_stats = RunStats()          # module-level singleton

def get_stats() -> RunStats: ...
def reset_stats() -> None: ...
```

Any module can call `get_stats().tavily_searches += 1` with a single import —
no parameter threading required.

`reset_stats()` is called at the top of `run_pipeline()` before any I/O starts.
This guarantees a clean slate for each run, including repeated calls to `run_pipeline()`
in the same process (e.g. batch mode, future test harness).

`display_run_stats(stats)` in `output.py` renders the final one-line summary
after the leads table in `main.py`:

```
API usage — Tavily 45 searches · Apollo 12 credits · Hunter 3 credits
```

The line is suppressed if all counters are zero — it doesn't appear on `--dry-run`.

## Billing accuracy

| Call site | Counter | When incremented |
|---|---|---|
| `search_all()` | `tavily_searches` | Once per batch, `+= len(queries)` |
| `search_one()` | `tavily_searches` | Once per call, `+= 1` |
| `_try_apollo()` (v1) | `apollo_credits` | Only when email is returned (Apollo charges 0 on no-match) |
| `_bulk_match_by_id()` (v2) | `apollo_credits` | Only when email is returned |
| `try_hunter()` | `hunter_credits` | Before the HTTP call (Hunter charges per request, win or loss) |

## Alternatives Considered

**Pass `RunStats` through function signatures**: Pure dependency injection —
each function receives the stats object explicitly. Rejected because it requires
signature changes in six modules (searcher, two enrichers, email_utils, runner,
main), including functions deep in async call chains. The coupling cost outweighs
the DI benefit for a counter this simple.

**Thread-local storage**: Would support multi-threaded execution. Rejected because
asyncio is single-threaded — thread-local adds complexity for no benefit in this
runtime model.

**Return counters from enrichment functions**: Each enrichment function returns a
`(result, credits_used)` tuple. Rejected — changes the public API of `enrich_emails`,
`search_all`, and `search_one`, which are called from multiple sites. Brittle.

**External file / Redis counter**: Persist credits to disk for longer-term tracking.
Rejected — out of scope for MVP. Dashboard-level tracking is better suited to a
proper observability layer; this is a per-run display concern.

## Consequences

### Positive
- Zero signature changes to any existing function
- Each call site adds exactly one line of code
- The singleton is naturally safe in asyncio's single-threaded event loop
- `reset_stats()` at the top of `run_pipeline()` prevents cross-run bleed
- Users see immediate credit feedback without opening any external dashboard

### Negative
- Global mutable state is a code smell in functional/DI-heavy codebases.
  Here it is acceptable: the module is tiny, the scope is single-run,
  and asyncio eliminates concurrency risks.
- If `run_pipeline()` is ever called concurrently (e.g. a future async batch mode
  running multiple ICPs in parallel), the singleton would accumulate counts from
  all runs into one. The fix at that point is to pass a `RunStats` instance
  per-run — `stats.py` is already structured to make that refactor trivial.

## Source Files

- `src/pipeline/stats.py` — singleton definition (`RunStats`, `get_stats`, `reset_stats`)
- `src/pipeline/runner.py` — calls `reset_stats()` at top of `run_pipeline()`
- `src/pipeline/searcher.py` — increments `tavily_searches`
- `src/agents/email_enricher.py` — increments `apollo_credits` (v1)
- `src/agents/email_enricher_v2.py` — increments `apollo_credits` (v2)
- `src/agents/email_utils.py` — increments `hunter_credits`
- `src/utils/output.py` — `display_run_stats(stats)` renders the summary line
- `src/main.py` — calls `display_run_stats(get_stats())` after leads table

## Related

- Email enrichment explanation: `explanation/email-enrichment.md`
- Search strategy explanation: `explanation/search-strategy.md`
- Env vars (API key config): `reference/env-vars.md`
