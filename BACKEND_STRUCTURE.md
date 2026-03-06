# Backend Structure — Lead Gen Factory

## Folder Layout

```
lead-gen-factory/
├── src/
│   ├── __init__.py
│   ├── main.py                  # CLI entry point (typer app)
│   ├── config.py                # All env/settings — single source of truth
│   │
│   ├── schemas/                 # Pydantic models (input/output contracts)
│   │   ├── __init__.py
│   │   ├── icp.py               # ICPSchema — validated ICP input
│   │   └── lead.py              # LeadSchema — structured lead output
│   │
│   ├── agents/                  # LLM-powered pipeline stages
│   │   ├── __init__.py
│   │   ├── query_generator.py   # ICP → search queries
│   │   ├── snippet_filter.py    # Snippet relevance pre-filter
│   │   ├── lead_extractor.py    # Page content → structured lead
│   │   └── icp_scorer.py        # Lead → ICP fit score + reasoning
│   │
│   ├── pipeline/                # Orchestration layer
│   │   ├── __init__.py
│   │   ├── searcher.py          # Tavily search execution (async)
│   │   ├── crawler.py           # crawl4ai execution (async)
│   │   ├── deduplicator.py      # Fuzzy dedup logic
│   │   └── runner.py            # Full pipeline orchestrator
│   │
│   └── utils/
│       ├── __init__.py
│       ├── output.py            # CSV writer + rich display
│       └── logging.py           # Logging config
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py              # Shared fixtures
│   ├── unit/
│   │   ├── agents/
│   │   │   ├── test_query_generator.py
│   │   │   ├── test_snippet_filter.py
│   │   │   ├── test_lead_extractor.py
│   │   │   └── test_icp_scorer.py
│   │   └── pipeline/
│   │       └── test_deduplicator.py
│   └── integration/
│       └── test_pipeline_runner.py
│
├── .claude/
│   └── tasks/                   # Active task plans (one per feature)
│
├── icp_examples/                # Example ICP JSON files
│   └── skillia_spain.json
│
├── CLAUDE.md
├── PRD.md
├── APP_FLOW.md
├── TECH_STACK.md
├── BACKEND_STRUCTURE.md
├── IMPLEMENTATION_PLAN.md
├── progress.txt
├── lessons.md
├── .env.example
├── .env                         # gitignored
├── .gitignore
├── requirements.txt
├── pyproject.toml
└── README.md
```

---

## Layer Rules

| Layer        | Responsibility                        | Can Import From              |
|--------------|---------------------------------------|------------------------------|
| `main.py`    | CLI commands, user I/O only           | pipeline/runner, schemas     |
| `pipeline/`  | Orchestration, calls agents           | agents, schemas, utils       |
| `agents/`    | LLM calls, prompt logic               | schemas, config              |
| `schemas/`   | Data contracts (Pydantic models only) | nothing                      |
| `config.py`  | Settings from env                     | nothing                      |
| `utils/`     | Pure helpers (no business logic)      | schemas, config              |

**Rule:** Agents never call other agents directly. The pipeline layer orchestrates.

---

## Key Schemas

### ICPInput (src/schemas/icp.py)
```python
# The ICP is free-text (markdown file or inline string).
# The LLM parses it into this internal structure for use in agents.
class ICPInput(BaseModel):
    raw_text: str                     # original markdown/text as provided
    # LLM-parsed fields (populated by icp_parser agent):
    target_roles: list[str]           # e.g. ["HR Director", "Head of People"]
    company_size_min: int             # e.g. 50
    company_size_max: int             # e.g. 500
    industries: list[str]             # e.g. ["technology", "fintech"]
    geographies: list[str]            # e.g. ["Spain", "Barcelona"]
    buying_signals: list[str]         # observable buying behaviors
    exclude_keywords: list[str]       # terms that disqualify a lead
    min_fit_score: int = 6            # 0-10 threshold for output
```
ICP text is parsed once at startup by an LLM call, then the structured
fields drive query generation and scoring throughout the pipeline.

### LeadSchema (src/schemas/lead.py)
```python
class LeadSchema(BaseModel):
    business: str
    first: str | None = None
    last: str | None = None
    email: str | None = None          # Empty in MVP
    linkedin: str | None = None
    website: str | None = None
    phone: str | None = None          # Empty in MVP
    date: str                         # ISO date (auto-filled)
    place_of_work: str | None = None
    icp_fit_score: int                # 0-10
    icp_fit_reason: str               # LLM explanation
    source_url: str                   # URL it was extracted from
```

---

## Config (src/config.py)
All config is accessed via a `Settings` Pydantic object — never `os.environ` raw:
```python
from src.config import settings

settings.tavily_api_key
settings.openrouter_api_key
settings.default_llm_model
settings.max_concurrent_crawls
```
