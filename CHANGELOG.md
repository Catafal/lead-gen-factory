# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

---

## [0.2.0] — 2026-03-08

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
- **New config vars** — `FIRECRAWL_API_KEY`, `SEEN_COMPANIES_PATH`, `GOOGLE_SHEET_ID`, `GOOGLE_SHEET_TAB`, `GOOGLE_CREDENTIALS_PATH`. All optional with safe defaults.
- **Diataxis docs** — Full `docs/pipeline/` documentation tree (ADRs, reference, how-to, explanation, tutorials).

### Changed

- **`call_llm_json()`** — Migrated from `json_object` to `json_schema` + `strict: True`. Callers unchanged; behaviour more reliable.
- **`contact_finder`** — Refactored from single-tier to 3-tier search with early exit. Now returns `contact_tier` and `job_position` alongside name/LinkedIn.
- **`runner.py`** — Integrates `SeenTracker` for cross-run dedup, `_resolve_website()` for missing websites, and calls `_sync_to_crm()` after CSV is written.
- **`_UNCRAWLABLE_DOMAINS` → `_DIRECTORY_DOMAINS`** — Renamed to reflect new semantics: these domains are only skipped when `FIRECRAWL_API_KEY` is **not** set. With Firecrawl, directory pages are included in the crawl.
- **`requirements.txt`** — Added `scrapling[fetchers]`, `firecrawl-py`, `gspread`, `thefuzz`, `python-levenshtein`.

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
