# Environment Variables Reference

All configuration is loaded from `.env` via `src/config.py` (pydantic-settings).
Never access `os.environ` directly anywhere else in the codebase.

## Required

| Variable | Description | Example |
|---|---|---|
| `TAVILY_API_KEY` | Tavily search API key | `tvly-abc123...` |
| `OPENROUTER_API_KEY` | OpenRouter LLM API key | `sk-or-abc123...` |

## Optional (have defaults)

| Variable | Default | Description |
|---|---|---|
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | OpenRouter base URL |
| `DEFAULT_LLM_MODEL` | `google/gemini-2.0-flash-001` | Primary LLM model |
| `FALLBACK_LLM_MODEL` | `anthropic/claude-3-5-haiku` | Fallback model |
| `MAX_SEARCH_RESULTS` | `10` | Tavily results per query (Pass 1) |
| `MAX_CONCURRENT_CRAWLS` | `5` | Parallel crawl4ai sessions |
| `MAX_CONTACT_SEARCHES` | `3` | Tavily results per company per tier (Pass 2) |
| `FIRECRAWL_API_KEY` | `""` | Firecrawl cloud API key — enables 3rd-tier crawl fallback |
| `SEEN_COMPANIES_PATH` | `seen_companies.json` | Cross-run dedup file path |
| `LOG_LEVEL` | `INFO` | Python logging level |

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

## Related

- Config source: `src/config.py`
- Cross-run dedup: `explanation/deduplication.md`
- First-run tutorial: `tutorials/first-run.md`
