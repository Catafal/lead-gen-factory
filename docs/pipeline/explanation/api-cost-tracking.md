# API Cost Tracking

Every pipeline run consumes credits from three external services. Before this feature,
users had no feedback on spend until they checked each provider's dashboard manually.

## What Gets Tracked

At the end of every full run, lgf prints a one-line summary:

```
API usage — Tavily 45 searches · Apollo 12 credits · Hunter 3 credits
```

This line only appears when at least one API was called. On `--dry-run` (no real
network calls), it is suppressed.

## Free-Tier Limits

| Service | Free tier | Resets |
|---|---|---|
| Tavily | 1,000 searches / month | Monthly |
| Apollo | 50 credits / month | Monthly |
| Hunter | 25 credits / month | Monthly |

A typical run against a 10-query ICP with 15 qualifying companies costs roughly:

| Stage | Calls | Notes |
|---|---|---|
| Pass 1 search | 10 | One per generated query |
| Pass 1 enrichment (size, news) | up to 30 | LinkedIn size + news per company |
| Pass 2 contact search | 30–75 | 3–5 Tavily calls per company |
| Email enrichment (Apollo) | 5–10 | Only on qualified leads that matched |
| Email enrichment (Hunter) | 1–3 | Only when Apollo misses |

A single well-scoped run can consume 75–130 Tavily credits. Users on the free tier
should treat each run as ~8–13% of their monthly budget.

## How the Counter Works

The tracker is a lightweight `RunStats` dataclass with three integer fields,
held in a module-level singleton in `src/pipeline/stats.py`:

```
Runner start
  └─ reset_stats()              ← zero all counters

search_all(queries)
  └─ +len(queries) to tavily    ← one credit per query dispatched

search_one(query) [called N times in Pass 1 and Pass 2]
  └─ +1 to tavily               ← one credit per targeted search

_try_apollo / _bulk_match_by_id
  └─ +1 to apollo (only on email found)  ← Apollo charges 0 on no-match

try_hunter
  └─ +1 to hunter (before HTTP call)     ← Hunter charges per request win or lose

Runner end → display_run_stats(get_stats())
```

### Why a singleton, not dependency injection

The counter needs to accumulate across many nested async functions. Passing it
through every function signature (six call sites across four modules) would add
coupling with no design benefit — asyncio's single-threaded event loop makes
module-level state safe and correct here.

See [ADR-018](../adr/ADR-018-api-credit-tracking.md) for the full decision record
including alternatives considered and the future path to per-run DI if batch mode
is ever added.

## Billing Accuracy

The counts are conservative and match provider billing rules:

- **Tavily**: counted at dispatch time. A query that fails (network error, rate limit)
  still counts — Tavily may still charge for the attempt.
- **Apollo**: counted only when an email is returned. Apollo's published pricing
  is "0 credits if no match" — this is reflected in the counter logic.
- **Hunter**: counted before the HTTP call because Hunter charges per request
  regardless of whether an email is found.

## What the Counter Does Not Track

- **Firecrawl** — used as a Tavily fallback on 432 rate-limit. Not tracked because
  Firecrawl's pricing model differs (page crawls, not searches) and it's optional.
- **OpenRouter (LLM)** — token-based billing requires a different counter shape.
  Not included in this implementation; OpenRouter's dashboard provides per-request
  token breakdowns.

## Source Files

- `src/pipeline/stats.py` — `RunStats`, `get_stats()`, `reset_stats()`
- `src/utils/output.py` — `display_run_stats(stats)`
- `src/pipeline/runner.py` — calls `reset_stats()` at the top of `run_pipeline()`
- `src/pipeline/searcher.py` — Tavily counters
- `src/agents/email_enricher.py` — Apollo v1 counter
- `src/agents/email_enricher_v2.py` — Apollo v2 counter
- `src/agents/email_utils.py` — Hunter counter

## Related

- Architecture decision: [ADR-018](../adr/ADR-018-api-credit-tracking.md)
- Email enrichment: [explanation/email-enrichment.md](email-enrichment.md)
- Search strategy: [explanation/search-strategy.md](search-strategy.md)
- Environment variables: [reference/env-vars.md](../reference/env-vars.md)
