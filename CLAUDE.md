# Project: Lead Gen Factory

## What This Is
A headless CLI pipeline that researches B2B leads for Skillia using ICP input.
It searches the internet (Tavily), crawls relevant pages (crawl4ai), extracts
structured lead data via LLM, scores ICP fit, deduplicates, and outputs CSV.

## Tech Stack
- Language: Python 3.12
- CLI: typer 0.15+
- Search: tavily-python 0.5+
- Web crawl: crawl4ai 0.6+
- LLM: OpenRouter via openai SDK (model: google/gemini-2.0-flash-001 default)
- Validation: pydantic v2
- Output: pandas + CSV
- Terminal UI: rich
- Async: asyncio (for parallel search/crawl)
- Env config: python-dotenv → config.py (NEVER access .env directly)

## Lead Output Schema (non-negotiable)
```
Business          # Company name
First             # Decision maker first name
Last              # Decision maker last name
Email             # Champion email (may be empty — manual enrichment later)
LinkedIn          # Contact LinkedIn URL
Website           # Company website
Phone             # (may be empty — manual enrichment later)
Date              # Date lead was found (ISO)
Place of Work     # Company / location info
ICP Fit Score     # 0-10 LLM score
ICP Fit Reason    # LLM reasoning
```

## Coding Conventions
- Max 200 lines per function
- Max 1000 lines per file
- All imports at top of file
- Use `src/config.py` for ALL env/config access — never `os.environ` directly
- Tests go in `tests/` mirroring `src/` structure
- snake_case for Python files and functions
- PascalCase for Pydantic models and classes

## Commands
- `python -m src.main research --icp icp_examples/skillia_spain.md` — Run full pipeline
- `python -m src.main research --icp-text "HR Directors at tech companies in Spain"` — Inline ICP
- `python -m src.main research --icp icp.md --dry-run` — Query gen only, no crawl
- `python -m pytest tests/` — Run tests

## File References
- See PRD.md for requirements
- See APP_FLOW.md for pipeline flow
- See BACKEND_STRUCTURE.md for folder layout and layer rules
- See IMPLEMENTATION_PLAN.md for step-by-step build order

## Known Gotchas
- crawl4ai requires playwright browsers: `playwright install chromium`
- OpenRouter needs OPENROUTER_API_KEY in .env
- Tavily free tier: 1000 searches/month — use pre-filter to avoid wasting quota
- Dedup is fuzzy company name match — don't exact-match (typos/abbreviations)
- Email/Phone intentionally left empty in MVP — schema must support null

## Current Focus
- See ROADMAP.md for planned features and backlog
