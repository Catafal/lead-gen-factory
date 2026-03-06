# Explanation Docs — Pipeline

Understanding-oriented docs. Answers "why does this work this way?"
Read these before writing code that touches the related component.

## Planned Docs

| Doc | Topic | Status |
|---|---|---|
| `pipeline-overview.md` | Full pipeline architecture and flow | planned |
| `icp-parsing.md` | How ICP files are parsed into search parameters | planned |
| `search-strategy.md` | How queries are generated and search results filtered | planned |
| `llm-extraction.md` | How LLM extracts structured leads from crawled pages | planned |
| `icp-scoring.md` | How leads are scored for ICP fit | planned |
| `deduplication.md` | Why fuzzy matching, how the dedup logic works | planned |

## Writing Guide

Explanation docs should:
- Answer "why" not "how" — no step-by-step instructions
- Include a mental model: what is this component and why does it exist?
- Show a diagram or ASCII flow where helpful
- Cross-link to ADRs for decisions and how-to guides for tasks
- Be thorough — depth is the point here

See `docs/README.md` for the Diataxis explanation template.
