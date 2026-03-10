# Explanation Docs — Pipeline

Understanding-oriented docs. Answers "why does this work this way?"
Read these before writing code that touches the related component.

## Planned Docs

| Doc | Topic | Status |
|---|---|---|
| `pipeline-overview.md` | Two-pass pipeline architecture and flow | complete |
| `contact-discovery.md` | LinkedIn snippet strategy and 3-tier contact fallback | complete |
| `icp-parsing.md` | How ICP files are parsed into search parameters | complete |
| `search-strategy.md` | How queries are generated and search results filtered | complete |
| `llm-extraction.md` | How LLM extracts structured leads from crawled pages | complete |
| `icp-scoring.md` | How leads are scored for ICP fit | complete |
| `deduplication.md` | Fuzzy dedup within-run + cross-run (SeenTracker) | complete |
| `email-enrichment.md` | Pass 3 email enrichment via Apollo + Hunter | complete |
| `multi-contact-discovery.md` | Multi-contact Pass 2 — multiple rows per company | complete |
| `api-cost-tracking.md` | How API credits are counted and displayed per run | complete |
| `checkpoint-resume.md` | How interrupted runs are saved and resumed via checkpoint file | complete |

## Writing Guide

Explanation docs should:
- Answer "why" not "how" — no step-by-step instructions
- Include a mental model: what is this component and why does it exist?
- Show a diagram or ASCII flow where helpful
- Cross-link to ADRs for decisions and how-to guides for tasks
- Be thorough — depth is the point here

See `docs/README.md` for the Diataxis explanation template.
