# Pipeline — Navigation Map

Goal-based routes. Pick the closest goal and follow the route.

## Goal-Based Routes

| If you want to... | Start here | Then |
|---|---|---|
| Install `lgf` globally (open-source setup) | `how-to/install-lgf.md` | `reference/cli-commands.md` |
| Run the pipeline for the first time | `tutorials/first-run.md` | `reference/cli-commands.md` |
| Understand the full pipeline flow | `explanation/pipeline-overview.md` | follow elaborates edges |
| Understand how contacts are found | `explanation/contact-discovery.md` | `adr/ADR-006-contact-tier-fallback.md` |
| Write an ICP file | `how-to/write-icp.md` | `reference/icp-format.md` |
| Look up the lead output schema | `reference/lead-schema.md` | — |
| Look up CLI flags | `reference/cli-commands.md` | — |
| Look up env vars | `reference/env-vars.md` | — |
| Understand ICP scoring | `explanation/icp-scoring.md` | `adr/ADR-001-openrouter.md` |
| Understand why fuzzy dedup | `adr/ADR-004-fuzzy-dedup.md` | `explanation/deduplication.md` |
| Reset or manage seen companies | `how-to/reset-seen-companies.md` | `adr/ADR-007-cross-run-dedup.md` |
| Understand the two-pass design | `adr/ADR-005-two-pass-pipeline.md` | `explanation/pipeline-overview.md` |
| Add a new search source | `how-to/add-search-source.md` | `explanation/search-strategy.md` |
| Change the LLM model | `how-to/change-llm-model.md` | `reference/env-vars.md` |
| Understand why json_schema over json_object | `adr/ADR-008-structured-outputs.md` | `explanation/llm-extraction.md` |
| Understand the crawler fallback chain | `adr/ADR-009-crawler-fallback.md` | `src/pipeline/crawler.py` |
| Narrow a run without changing the ICP file | `reference/cli-commands.md` (`--focus`) | — |
| Reuse an ICP across multiple runs | `reference/cli-commands.md` (`lgf profile`) | `adr/ADR-017-lgf-cli-packaging.md` |
| Understand the global config / open-source packaging | `adr/ADR-017-lgf-cli-packaging.md` | `reference/env-vars.md` |
| Tune pipeline speed / API rate limits | `reference/env-vars.md` (`MAX_CONCURRENT_EXTRACTIONS`) | `adr/ADR-016-parallel-extraction.md` |
| See all architectural decisions | `adr/index.md` | — |

## Most-Linked Docs

| Doc | Linked from |
|---|---|
| `explanation/pipeline-overview.md` | book, navigation map, tutorial |
| `reference/lead-schema.md` | ADR-003, book, reference index |
| `reference/env-vars.md` | tutorial, how-to/run, how-to/change-llm |
| `reference/cli-commands.md` | tutorial, how-to/run |
