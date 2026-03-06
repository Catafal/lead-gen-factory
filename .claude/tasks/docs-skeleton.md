# Task: Documentation Skeleton (Agentic Doc System)

## Goal
Create the folder structure and stub files for the Diataxis + YAML-graph documentation
system from the Notion strategy doc. **No actual content** — skeletons/stubs only.
The user will fill in the documentation later.

## What Already Exists
- `memory/` folder is already set up correctly with:
  - `architecture/`, `decisions/`, `learnings/` subfolders (patterns/ is missing)
  - Numbered files following the convention
- `docs/` folder does NOT exist yet

## Folder Structure to Create

```
docs/
├── README.md               ← Meta-guide: what Diataxis is, how to navigate
├── index.md                ← Project portal: status table + quick routes
├── graph/
│   ├── README.md           ← How to use the YAML graph
│   ├── catalog.yaml        ← All docs as nodes (start with stubs for planned docs)
│   ├── edges.yaml          ← Relationships between nodes
│   ├── topics.yaml         ← Topic taxonomy
│   └── aliases.yaml        ← Short names → canonical IDs
├── books/
│   └── lead-gen-factory.md ← Full linear reading path (chapters = stubs)
└── pipeline/               ← Main component (CLI pipeline, not "backend")
    ├── index.md            ← Pipeline hub: what it is, links to subsections
    ├── NAVIGATION_MAP.md   ← Goal-based routes table
    ├── adr/
    │   ├── index.md        ← ADR registry table
    │   └── ADR-000-template.md
    ├── explanation/
    │   └── index.md        ← Stub listing planned explanation docs
    ├── how-to/
    │   └── index.md        ← Stub listing planned how-to guides
    ├── reference/
    │   └── index.md        ← Stub listing planned reference docs
    └── tutorials/
        └── index.md        ← Stub listing planned tutorials
```

Also: add `memory/patterns/` subfolder (missing from current memory/ setup).

## Files to Create (13 total)

1. `memory/patterns/.gitkeep` — add missing patterns subfolder
2. `docs/README.md` — meta-guide stub
3. `docs/index.md` — project portal stub
4. `docs/graph/README.md` — graph usage guide stub
5. `docs/graph/catalog.yaml` — seeded with stubs for planned docs
6. `docs/graph/edges.yaml` — empty edges list
7. `docs/graph/topics.yaml` — seeded with pipeline topic domains
8. `docs/graph/aliases.yaml` — seeded with a few obvious aliases
9. `docs/books/lead-gen-factory.md` — chapter-structure stub
10. `docs/pipeline/index.md` — pipeline hub stub
11. `docs/pipeline/NAVIGATION_MAP.md` — goal routes table stub
12. `docs/pipeline/adr/index.md` — ADR registry (empty table)
13. `docs/pipeline/adr/ADR-000-template.md` — ADR template
14. `docs/pipeline/explanation/index.md` — stub
15. `docs/pipeline/how-to/index.md` — stub
16. `docs/pipeline/reference/index.md` — stub
17. `docs/pipeline/tutorials/index.md` — stub

## Conventions
- All stubs marked with `[TODO]` so they're easy to grep for incomplete docs
- Graph catalog seeded with `status: planned` for all docs not yet written
- Use kebab-case IDs in graph: `type-component-topic`
- ADRs numbered from ADR-001 (template is ADR-000)

## Status
- [x] Plan reviewed
- [x] Implementation complete
