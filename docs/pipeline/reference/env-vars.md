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
| `MAX_CONCURRENT_CRAWLS` | `5`                            | Parallel crawl4ai sessions                                |
| `MAX_CONTACT_SEARCHES`  | `3`                            | Tavily results per company per tier (Pass 2)              |
| `FIRECRAWL_API_KEY`     | `""`                           | Firecrawl cloud API key — enables 3rd-tier crawl fallback |
| `SEEN_COMPANIES_PATH`   | `seen_companies.json`          | Cross-run dedup file path                                 |
| `LOG_LEVEL`             | `INFO`                         | Python logging level                                      |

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
- **`FIRECRAWL_API_KEY`**: leave empty to run without Firecrawl (crawl4ai + Scrapling
  only). Set it when you expect a lot of JS-heavy pages that Scrapling can't render.
  Each Firecrawl call costs quota — it is only triggered when the two local backends fail.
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
