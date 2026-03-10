# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

---

## [0.2.0] — 2026-03-10

### Added

- **Google Sheets CRM sync** (`crm_sync.py`) — After each run, net-new leads are pushed to a Google Sheet automatically. Deduplicates against the current sheet state (fuzzy company name + exact LinkedIn URL) before writing. Opt-in: sync is skipped when `GOOGLE_SHEET_ID` is not set. See [ADR-010](docs/pipeline/adr/ADR-010-google-sheets-crm.md) and `how-to/setup-google-sheets.md`.
- **Tavily inline content** (`searcher.py`) — `include_raw_content=True` is now enabled on all Tavily queries. Pages whose content Tavily already fetched skip `crawl_urls()` entirely, reducing Pass 1 latency. See [ADR-011](docs/pipeline/adr/ADR-011-tavily-inline-content.md).
- **Website resolution fallback** (`runner.py`) — Companies discovered from news articles that have no `website` field are now resolved via a targeted Tavily search after deduplication. Fills the `website` column for leads that would otherwise have it empty. See [ADR-011](docs/pipeline/adr/ADR-011-tavily-inline-content.md).
- **`job_position` field** (`schemas/lead.py`) — Captures the exact job title of the discovered contact (e.g. `HR Director`, `COO`, `Founder`). Written to CSV and to the Google Sheet `Job Position` column.
- **3-backend crawler fallback** (`crawler.py`) — crawl4ai → Scrapling → Firecrawl per URL. Fixes 0-lead runs caused by JS-rendered/bot-protected pages. Firecrawl is opt-in via `FIRECRAWL_API_KEY`. See [ADR-009](docs/pipeline/adr/ADR-009-crawler-fallback.md).
- **Cross-run company deduplication** (`seen_tracker.py`) — Persistent JSON file prevents re-processing companies across runs. Saves Tavily + LLM quota on weekly runs. See [ADR-007](docs/pipeline/adr/ADR-007-cross-run-dedup.md) and `how-to/reset-seen-companies.md`.
- **3-tier contact fallback** (`contact_finder.py`) — HR Director → COO/Operations → CEO/Founder. Raises contact hit-rate for companies that don't have an obvious HR presence online. See [ADR-006](docs/pipeline/adr/ADR-006-contact-tier-fallback.md).
- **Structured LLM outputs** (`llm.py`) — All agents now use `json_schema` mode with `strict: True`. Eliminates JSON parse failures, array-instead-of-object responses, and truncated URLs. See [ADR-008](docs/pipeline/adr/ADR-008-structured-outputs.md).
- **`--focus` CLI flag** — Narrows a run without rewriting the ICP file. Prepended as a `HIGHEST PRIORITY` constraint; all agents pick it up automatically.
- **Multi-contact discovery** (`contact_finder.py`) — Companies that score above `MULTI_THREAD_SCORE_THRESHOLD` (default 6.0) get multiple contacts searched in parallel. Produces 2–3 rows per high-fit company. See [ADR-013](docs/pipeline/adr/ADR-013-multi-contact-discovery.md).
- **Parallel extraction** (`runner.py`) — Pass 1 company extraction and Pass 2 contact discovery both run under a shared `asyncio.Semaphore`. Reduces a 30-company run from ~25 min to ~8 min at default concurrency. See [ADR-016](docs/pipeline/adr/ADR-016-parallel-extraction.md).
- **Email enrichment v2** (`email_enricher_v2.py`) — Apollo search-first path: finds the right HR/People champion by role at the company domain (rather than matching the Tavily-found name). Set `APOLLO_ENRICHER_VERSION=v2` to enable. See [ADR-012](docs/pipeline/adr/ADR-012-email-enrichment.md).
- **Hiring signal** (`runner.py`) — Qualified leads are tagged `hiring_signal=True` when the company has active HR/People/L&D job postings. One Tavily search per company, runs in parallel.
- **Firecrawl search fallback** (`searcher.py`) — When Tavily returns a 429/432 rate-limit error, the same query is retried against Firecrawl `/v2/search` automatically. Requires `FIRECRAWL_API_KEY`. See [ADR-014](docs/pipeline/adr/ADR-014-firecrawl-search-fallback.md).
- **API credit tracking** (`stats.py`) — After each run, shows `Tavily N searches · Apollo N credits · Hunter N credits`. Helps free-tier users stay within monthly limits. See [ADR-018](docs/pipeline/adr/ADR-018-api-credit-tracking.md).
- **Checkpoint resume** (`checkpoint.py`) — Scored leads are saved to `~/.lgf/data/checkpoint.json` after each company in Pass 2. If a run is interrupted, the next run with the same ICP resumes from where it left off — no quota wasted, no leads lost. See [ADR-019](docs/pipeline/adr/ADR-019-checkpoint-resume-and-model-flag.md).
- **`--model` flag** — Override the LLM model for a single run without changing saved config. Any OpenRouter model ID accepted. See [ADR-019](docs/pipeline/adr/ADR-019-checkpoint-resume-and-model-flag.md).
- **`lgf update` command** — Updates lgf via `pipx upgrade`. Falls back to manual instructions for editable installs.
- **Update notifications** — At the end of each successful run, lgf checks GitHub for a newer release (cached 24h) and shows a notice if one is available.
- **MkDocs GitHub Pages** — Documentation site auto-deploys to GitHub Pages on every push to `main` that touches `docs/` or `mkdocs.yml`. See `how-to/deploy-docs.md`.
- **`lgf` global binary** (`pyproject.toml`) — Packaged as a `pipx`-installable CLI. `lgf init`, `lgf doctor`, `lgf profile`, `lgf config`, `lgf research`, `lgf validate-icp`, `lgf update`. See [ADR-017](docs/pipeline/adr/ADR-017-lgf-cli-packaging.md).
- **ICP profiles** (`~/.lgf/profiles/`) — Save and reuse named ICP files with `lgf profile add/list/remove`. Load with `--profile <name>`.
- **`lgf config`** — View and set pipeline config (`DEFAULT_LLM_MODEL`, `FALLBACK_LLM_MODEL`, etc.) without editing `.env` directly.
- **New config vars** — `FIRECRAWL_API_KEY`, `SEEN_COMPANIES_PATH`, `GOOGLE_SHEET_ID`, `GOOGLE_SHEET_TAB`, `GOOGLE_CREDENTIALS_PATH`, `MULTI_THREAD_SCORE_THRESHOLD`, `APOLLO_ENRICHER_VERSION`. All optional with safe defaults.
- **Full documentation suite** — Diataxis `docs/pipeline/` tree: 19 ADRs, 11 explanations, 8 how-to guides, 4 reference pages, 1 tutorial, doc graph (`catalog.yaml`, `edges.yaml`).

### Changed

- **`call_llm_json()`** — Migrated from `json_object` to `json_schema` + `strict: True`. Callers unchanged; behaviour more reliable.
- **`contact_finder`** — Refactored from single-tier to 3-tier search with early exit. Now returns `contact_tier` and `job_position` alongside name/LinkedIn.
- **`runner.py`** — Integrates `SeenTracker` for cross-run dedup, `_resolve_website()` for missing websites, checkpoint resume, and calls `_sync_to_crm()` after CSV is written.
- **`_UNCRAWLABLE_DOMAINS` → `_DIRECTORY_DOMAINS`** — Renamed to reflect new semantics: these domains are only skipped when `FIRECRAWL_API_KEY` is **not** set. With Firecrawl, directory pages are included in the crawl.
- **`pyproject.toml`** — Migrated from `requirements.txt` to declarative `[project.dependencies]`. Added `scrapling[fetchers]`, `firecrawl-py`, `gspread`, `thefuzz`, `python-levenshtein`.

---

## [0.1.0] — 2026-03-06

### Added

- **Project planning** — Complete documentation suite: PRD, APP_FLOW, BACKEND_STRUCTURE, TECH_STACK, IMPLEMENTATION_PLAN
- **Memory system** — Architecture decisions, learnings, and design rationale in `memory/`
- **ICP example** — Skillia Spain ICP example (`icp_examples/skillia_spain.md`)
- **Open-source readiness** — README, CONTRIBUTING, SECURITY, LICENSE (CC BY-NC 4.0), NOTICE, CHANGELOG
- **Core pipeline** — Two-pass pipeline: ICP → query generation → search → crawl → company extraction → ICP scoring → contact discovery → CSV output

---

## Legend

- **Added:** New features
- **Changed:** Changes in existing functionality
- **Deprecated:** Soon-to-be removed features
- **Removed:** Removed features
- **Fixed:** Bug fixes
- **Security:** Security improvements

---

**Links:**

- [GitHub Repository](https://github.com/Catafal/lead-gen-factory)
