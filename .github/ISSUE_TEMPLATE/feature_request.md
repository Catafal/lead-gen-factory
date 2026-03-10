---
name: Feature request
about: Propose a new capability or improvement
title: "[feat] "
labels: enhancement
assignees: Catafal
---

## Problem / motivation

<!-- What problem does this solve? What's missing? -->

## Proposed solution

<!-- Describe the feature you'd like. Be as specific as possible. -->

## Alternatives considered

<!-- Any other approaches you thought about? Why did you rule them out? -->

## Pipeline stage affected

<!-- Which part of the pipeline does this touch? -->

- [ ] ICP parsing (`src/agents/icp_parser.py`)
- [ ] Query generation (`src/agents/query_generator.py`)
- [ ] Search (`src/pipeline/searcher.py`)
- [ ] Crawling (`src/pipeline/crawler.py`)
- [ ] LLM extraction (`src/agents/company_extractor.py`)
- [ ] Contact discovery (`src/agents/contact_finder.py`)
- [ ] Email enrichment (`src/agents/email_enricher*.py`)
- [ ] ICP scoring (`src/agents/icp_scorer.py`)
- [ ] Deduplication (`src/pipeline/deduplicator.py`)
- [ ] CRM sync (`src/pipeline/crm_sync.py`)
- [ ] CLI / commands (`src/commands/`)
- [ ] Output / reporting (`src/utils/output.py`)
- [ ] Other / new module

## Additional context

<!-- Mockups, examples from other tools, links, etc. -->
