# Environment Variables Reference

All configuration is loaded from `.env` via `src/config.py` (pydantic-settings).
Never access `os.environ` directly anywhere else in the codebase.

## Required

| Variable             | Description            | Example           |
| -------------------- | ---------------------- | ----------------- |
| `TAVILY_API_KEY`     | Tavily search API key  | `tvly-abc123...`  |
| `OPENROUTER_API_KEY` | OpenRouter LLM API key | `sk-or-abc123...` |

## Optional (have defaults)

| Variable                | Default                        | Description                                               |
| ----------------------- | ------------------------------ | --------------------------------------------------------- |
| `OPENROUTER_BASE_URL`   | `https://openrouter.ai/api/v1` | OpenRouter base URL                                       |
| `DEFAULT_LLM_MODEL`     | `google/gemini-2.0-flash-001`  | Primary LLM model                                         |
| `FALLBACK_LLM_MODEL`    | `anthropic/claude-3-5-haiku`   | Fallback model                                            |
| `MAX_SEARCH_RESULTS`    | `10`                           | Tavily results per query (Pass 1)                         |
| `MAX_CONCURRENT_CRAWLS`      | `5`  | Parallel crawl4ai sessions                                            |
| `MAX_CONTACT_SEARCHES`       | `3`  | Tavily results per company per tier (Pass 2)                          |
| `MAX_CONCURRENT_EXTRACTIONS` | `5`  | Parallel LLM calls: Pass 1 `extract_company` + Pass 2 per-company block |
| `FIRECRAWL_API_KEY`     | `""`                           | Firecrawl cloud API key — enables 3rd-tier crawl fallback AND Tavily 432 search fallback |
| `SEEN_COMPANIES_PATH`   | `seen_companies.json`          | Cross-run dedup file path                                 |
| `LOG_LEVEL`             | `INFO`                         | Python logging level                                      |
| `MULTI_THREAD_SCORE_THRESHOLD` | `6.0`                 | Avg rubric score (0–10) to trigger multi-contact search per company |

## Email Enrichment (Optional)

All three variables default to empty / `"v1"`. Enrichment is silently skipped when no API key is set.

| Variable                   | Default | Description                                                                                  |
| -------------------------- | ------- | -------------------------------------------------------------------------------------------- |
| `APOLLO_API_KEY`           | `""`    | Apollo.io **master** API key (Settings → Integrations → Apollo API → toggle master key)     |
| `HUNTER_API_KEY`           | `""`    | Hunter.io API key (dashboard.hunter.io)                                                      |
| `APOLLO_ENRICHER_VERSION`  | `"v1"`  | `"v1"` = match by name (fast); `"v2"` = search by role then enrich by ID (higher quality)  |

**v1 vs v2:**
- `v1` — calls Apollo `/people/match` with the name Pass 2 found. Fast, 1 API call.
  Falls back to Hunter if Apollo misses.
- `v2` — searches Apollo for the best HR/People title at the company domain (free), then
  enriches by Apollo person ID (1 credit). Finds the right champion regardless of who
  Tavily surfaced. Falls back to Hunter if Apollo has no coverage for the domain.

**Apollo key type:** must be a **master key**. Regular scoped keys return 401 on
`/people/match` and `/mixed_people/search`. Toggle "Set as master key" in Apollo settings.

**GDPR note:** Spain is EU territory. `reveal_personal_emails=true` is blocked for GDPR
contacts — but this does not affect work emails (`name@company.com`), which are returned
from Apollo's professional database without that flag.

## Google Sheets CRM Sync (Optional)

All three variables must be set to enable CRM sync. If `GOOGLE_SHEET_ID` is empty, the sync step is silently skipped — the CSV is still written normally.

| Variable                  | Default              | Description                                                             |
| ------------------------- | -------------------- | ----------------------------------------------------------------------- |
| `GOOGLE_SHEET_ID`         | `""`                 | Google Sheets file ID (the string between `/d/` and `/edit` in the URL) |
| `GOOGLE_SHEET_TAB`        | `Sheet1`             | Tab name at the bottom of the spreadsheet                               |
| `GOOGLE_CREDENTIALS_PATH` | `client_secret.json` | Path to OAuth 2.0 Desktop App credentials file                          |

## .env Setup

```bash
cp .env.example .env
# edit .env and fill in your keys
```

## Accessing Config in Code

```python
from src.config import settings

settings.tavily_api_key
settings.default_llm_model
settings.max_contact_searches
settings.seen_companies_path
```

**Never** use `os.environ.get("TAVILY_API_KEY")` directly.

## Tuning Tips

- **`MAX_CONTACT_SEARCHES`**: lower = fewer Tavily calls in Pass 2 but higher risk of
  missing a good snippet. 3 is the sweet spot for cost vs. quality.
- **`SEEN_COMPANIES_PATH`**: set to an absolute path to share one seen-file across
  multiple ICP runs. Useful when running different ICPs against the same market.
- **`FIRECRAWL_API_KEY`**: serves two independent roles:
  1. **Crawl fallback** — triggered in Pass 1 when crawl4ai + Scrapling both fail on a URL.
  2. **Search fallback** — triggered automatically when Tavily returns a 432 rate-limit
     error. The same search query is retried against Firecrawl `/v2/search`. Both roles
     share the same key and quota. Leave empty to disable both.
- **`MAX_CONCURRENT_EXTRACTIONS`**: controls how many companies run in parallel in Pass 1
  (LLM extraction) and Pass 2 (contact search + scoring). The same semaphore governs
  both passes because both bottleneck on the OpenRouter LLM endpoint. Default 5 is
  safe for free-tier OpenRouter (60 RPM). On paid tiers (1000+ RPM) set to `10`–`20`
  for a further latency reduction. Set to `1` to restore fully sequential behaviour
  (useful for debugging or when diagnosing rate-limit errors).
- **`MULTI_THREAD_SCORE_THRESHOLD`**: controls which companies get multi-contact search.
  The LLM rubric scores 5 dimensions (0–10); the average must meet this threshold.
  Default 6.0 fires for funded scale-ups (100+ employees, Series A+).
  Set to `10` to disable multi-threading entirely. Set to `4` to enable for most companies.
- **`GOOGLE_SHEET_ID`**: the long alphanumeric string in the sheet URL:
  `https://docs.google.com/spreadsheets/d/**<SHEET_ID>**/edit`.
  Leave empty to disable CRM sync entirely.
- **`GOOGLE_SHEET_TAB`**: must match the tab label exactly (case-sensitive). Defaults to
  `Sheet1`. If your sheet uses a different label (e.g. "Leads" or "Pipeline"), set this.
- **`GOOGLE_CREDENTIALS_PATH`**: download this from Google Cloud Console → APIs & Services
  → Credentials → OAuth 2.0 Client IDs → Download JSON. The first run opens a browser
  tab for one-time authorization; subsequent runs are fully silent.

## Related

- Config source: `src/config.py`
- Cross-run dedup: `explanation/deduplication.md`
- CRM sync setup: `how-to/setup-google-sheets.md`
- CRM sync decision: `adr/ADR-010-google-sheets-crm.md`
- First-run tutorial: `tutorials/first-run.md`
