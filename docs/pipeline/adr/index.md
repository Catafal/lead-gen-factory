# Architecture Decision Records

Permanent log of key decisions made while building the pipeline.
Add a new ADR whenever a decision changes architecture, constraints, or standards.

| ADR                                         | Decision                                                      | Status   |
| ------------------------------------------- | ------------------------------------------------------------- | -------- |
| [ADR-001](ADR-001-openrouter.md)            | Use OpenRouter as LLM provider                                | Accepted |
| [ADR-002](ADR-002-markdown-icp.md)          | ICP input as free-text markdown                               | Accepted |
| [ADR-003](ADR-003-csv-output.md)            | CSV as output format (not database)                           | Accepted |
| [ADR-004](ADR-004-fuzzy-dedup.md)           | Fuzzy string matching for deduplication                       | Accepted |
| [ADR-005](ADR-005-two-pass-pipeline.md)     | Two-pass pipeline (company then contact)                      | Accepted |
| [ADR-006](ADR-006-contact-tier-fallback.md) | 3-tier contact fallback (hr → ops → CEO)                      | Accepted |
| [ADR-007](ADR-007-cross-run-dedup.md)       | Cross-run dedup via SeenTracker JSON file                     | Accepted |
| [ADR-008](ADR-008-structured-outputs.md)    | Structured outputs via json_schema mode (strict: True)        | Accepted |
| [ADR-009](ADR-009-crawler-fallback.md)      | 3-backend crawler fallback (crawl4ai → Scrapling → Firecrawl) | Accepted |
| [ADR-010](ADR-010-google-sheets-crm.md)     | Google Sheets CRM sync via gspread OAuth                      | Accepted |
| [ADR-011](ADR-011-tavily-inline-content.md) | Tavily inline content + website resolution fallback           | Accepted |
| [ADR-012](ADR-012-email-enrichment.md)      | Email enrichment via Apollo (v1 match / v2 search) + Hunter  | Accepted |
| [ADR-013](ADR-013-multi-contact-discovery.md) | Multi-contact discovery — multiple rows per company         | Accepted |
| [ADR-014](ADR-014-firecrawl-search-fallback.md) | Firecrawl search as Tavily rate-limit fallback            | Accepted |
| [ADR-015](ADR-015-pipeline-efficiency-pass.md)  | News enrichment scoped to normal companies + shared email utils | Accepted |
| [ADR-016](ADR-016-parallel-extraction.md)       | Parallel company extraction (Pass 1) + parallel contact discovery (Pass 2) | Accepted |
| [ADR-017](ADR-017-lgf-cli-packaging.md)         | Package as globally-installable `lgf` CLI with `~/.lgf/` config home       | Accepted |
| [ADR-018](ADR-018-api-credit-tracking.md)       | Module-level singleton for per-run API credit tracking                      | Accepted |
| [ADR-019](ADR-019-checkpoint-resume-and-model-flag.md) | Checkpoint resume for interrupted runs + `--model` per-run override  | Accepted |

## ADR Template

Copy `ADR-000-template.md` for new decisions.
