# Implementation Plan — Lead Gen Factory

> Build order: foundation → pipeline stages → orchestration → CLI → polish.
> Each step must pass before moving to the next.

---

## Phase 1: Project Foundation

### 1.1 — Repo & Environment Setup
- [ ] Create `.gitignore` (Python standard + .env)
- [ ] Create `requirements.txt` with pinned deps (TECH_STACK.md)
- [ ] Create `pyproject.toml` (project metadata + pytest config)
- [ ] Create `.env.example`
- [ ] Create virtual environment: `python -m venv .venv`
- [ ] Install dependencies: `pip install -r requirements.txt`
- [ ] Install playwright: `playwright install chromium`
- [ ] Verify: `python -c "import tavily, crawl4ai, typer, pydantic, rich"`

### 1.2 — Core Config & Schemas
- [ ] Create `src/config.py` — Pydantic Settings reading from .env
- [ ] Create `src/schemas/icp.py` — ICPSchema with full validation
- [ ] Create `src/schemas/lead.py` — LeadSchema
- [ ] Create `icp_examples/skillia_spain.md` — working example ICP (markdown format)
- [ ] Test: `python -m pytest tests/unit/` (schemas parse correctly)

---

## Phase 2: Pipeline Agents (LLM stages)

### 2.0 — ICP Parser Agent
- [ ] Create `src/agents/icp_parser.py`
- [ ] Input: raw ICP text (str) → Output: ICPInput (structured Pydantic model)
- [ ] LLM extracts: roles, size, industries, geo, signals, excludes
- [ ] Runs once at pipeline startup — result passed to all subsequent agents
- [ ] Test: parse `icp_examples/skillia_spain.md` → verify all fields populated

### 2.1 — Query Generator Agent
- [ ] Create `src/agents/query_generator.py`
- [ ] Input: ICPSchema → Output: list[str] (8-12 search queries)
- [ ] Prompt: generate diverse queries (LinkedIn, news, directories, job boards)
- [ ] Test with real ICP, verify query variety

### 2.2 — Snippet Pre-filter Agent
- [ ] Create `src/agents/snippet_filter.py`
- [ ] Input: list of {url, snippet, title} → Output: list of relevant {url}
- [ ] Batch call to minimize LLM API calls
- [ ] Test: irrelevant snippets correctly dropped

### 2.3 — Lead Extractor Agent
- [ ] Create `src/agents/lead_extractor.py`
- [ ] Input: page markdown content + ICP → Output: LeadSchema | None
- [ ] Structured output via Pydantic (LLM JSON mode)
- [ ] Handles: page has no lead → returns None gracefully
- [ ] Test with sample page content

### 2.4 — ICP Scorer Agent
- [ ] Create `src/agents/icp_scorer.py`
- [ ] Input: LeadSchema + ICPSchema → Output: (score: int, reason: str)
- [ ] Score 0-10 with explicit reasoning
- [ ] Test with high-fit and low-fit lead samples

---

## Phase 3: Pipeline Execution

### 3.1 — Tavily Searcher
- [ ] Create `src/pipeline/searcher.py`
- [ ] Async: run all queries concurrently via asyncio.gather
- [ ] Returns: list of {url, snippet, title, query}
- [ ] Rate limit handling (Tavily free: 1000/month)
- [ ] Test: real Tavily call with 2 queries

### 3.2 — crawl4ai Crawler
- [ ] Create `src/pipeline/crawler.py`
- [ ] Async: crawl URLs concurrently (MAX_CONCURRENT_CRAWLS limit)
- [ ] Returns: {url: str, content: str} per successful crawl
- [ ] Skip + log failed/empty pages
- [ ] Test: crawl 3 known good URLs

### 3.3 — Deduplicator
- [ ] Create `src/pipeline/deduplicator.py`
- [ ] Fuzzy match on `business` field (thefuzz, threshold 85)
- [ ] On collision: keep lead with higher icp_fit_score
- [ ] Returns: deduplicated list[LeadSchema]
- [ ] Test: 5 leads with 2 obvious duplicates → 3 unique

### 3.4 — Pipeline Runner (orchestrator)
- [ ] Create `src/pipeline/runner.py`
- [ ] Calls all stages in order:
  1. query_generator → queries
  2. searcher → raw results
  3. snippet_filter → filtered URLs
  4. crawler → page contents
  5. lead_extractor → raw leads
  6. icp_scorer → scored leads
  7. deduplicator → unique leads
  8. filter by min_fit_score
- [ ] Progress callbacks (for rich display)
- [ ] Returns: list[LeadSchema]
- [ ] Integration test: full run with sample ICP (mocked APIs)

---

## Phase 4: CLI & Output

### 4.1 — CSV Output + Rich Display
- [ ] Create `src/utils/output.py`
- [ ] write_csv(leads, path) — pandas DataFrame → CSV
- [ ] display_leads_table(leads) — rich Table with color-coded scores
- [ ] display_queries_table(queries) — for dry-run mode

### 4.2 — CLI Entry Point
- [ ] Create `src/main.py` — typer app
- [ ] Command: `research` — full pipeline run
- [ ] Command: `validate-icp` — schema validation only
- [ ] Flags: --icp, --output, --dry-run, --min-score, --verbose
- [ ] Test: `python -m src.main --help` works correctly

---

## Phase 5: Polish & Example ICP

### 5.1 — Skillia Spain ICP
- [ ] Write `icp_examples/skillia_spain.json` with real ICP data
- [ ] Run full pipeline end-to-end
- [ ] Verify output CSV has ≥ 10 leads at score ≥ 6

### 5.2 — README
- [ ] Write `README.md` — setup, usage, ICP schema reference

### 5.3 — Final Verification
- [ ] All tests pass: `python -m pytest tests/`
- [ ] Full run completes in < 5 minutes
- [ ] Output CSV has all required fields
- [ ] .env.example is complete

---

## Progress Tracking
→ See progress.txt for current status of each step above.
