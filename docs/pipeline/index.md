# Pipeline — Documentation Hub

> [TODO: One-paragraph description of the pipeline architecture]

## What's in This Section

| Subfolder | What it contains |
|---|---|
| `tutorials/` | Learning-oriented: step-by-step from zero to a working result |
| `how-to/` | Task-oriented: direct steps for specific tasks |
| `reference/` | Lookup-oriented: exact specs, schemas, env vars, CLI flags |
| `explanation/` | Understanding-oriented: the "why" behind design decisions |
| `adr/` | Decision records: permanent log of architectural choices |

## Architecture Overview

[TODO: ASCII diagram or description of the pipeline stages]

```
ICP input → Query gen → Tavily search → crawl4ai crawl → LLM extraction → ICP scoring → Dedup → CSV output
```

## Open Decisions

[TODO: List any decisions that are still unresolved and blocking implementation]

## Key Links

- Navigation map (goal-based routes): `NAVIGATION_MAP.md`
- Full linear reading path: `docs/books/lead-gen-factory.md`
- All docs as graph: `docs/graph/catalog.yaml`
