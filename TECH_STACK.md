# Tech Stack — Lead Gen Factory

> All versions pinned. No "latest". Update deliberately.

## Runtime
- Python 3.12

## CLI
- typer==0.15.1          # CLI framework (modern, type-driven)

## Search & Crawl
- tavily-python==0.5.0   # Tavily search API client
- crawl4ai==0.6.3        # Async web crawler with LLM-friendly output

## LLM
- openai==1.68.2         # OpenAI-compatible SDK — used with OpenRouter base URL
- Provider: OpenRouter (https://openrouter.ai)
- Default model: google/gemini-2.0-flash-001 (fast, cheap, good extraction)
- Fallback model: anthropic/claude-3-5-haiku (for complex extractions)

## Data Validation
- pydantic==2.10.6       # ICP schema + Lead schema validation

## Output
- pandas==2.2.3          # CSV writing + deduplication logic
- thefuzz==0.22.1        # Fuzzy string matching for dedup
- python-Levenshtein==0.27.0  # Speed up thefuzz

## Terminal UI
- rich==13.9.4           # Tables, progress bars, colored output

## Config / Env
- python-dotenv==1.0.1   # Load .env file
- All config accessed via src/config.py (never os.environ directly)

## Dev / Testing
- pytest==8.3.4
- pytest-asyncio==0.24.0
- pytest-mock==3.14.0

## External APIs (keys in .env)
| Service    | Purpose          | Env Var              |
|------------|------------------|----------------------|
| Tavily     | Web search       | TAVILY_API_KEY       |
| OpenRouter | LLM inference    | OPENROUTER_API_KEY   |

## System Requirements
- playwright chromium (for crawl4ai): `playwright install chromium`
- No database — CSV output only for MVP

## .env Template
```
TAVILY_API_KEY=tvly-...
OPENROUTER_API_KEY=sk-or-...
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
DEFAULT_LLM_MODEL=google/gemini-2.0-flash-001
FALLBACK_LLM_MODEL=anthropic/claude-3-5-haiku
MAX_SEARCH_RESULTS=10       # per query
MAX_CONCURRENT_CRAWLS=5     # parallel crawl limit
LOG_LEVEL=INFO
```
