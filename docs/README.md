# Documentation System — Lead Gen Factory

This folder uses the **Diataxis framework** + **YAML graph navigation** to keep docs
useful for both humans and AI agents.

## The Two Layers

| Layer | Location | Purpose |
|---|---|---|
| `memory/` | project root | Accumulated knowledge — lessons, decisions, patterns. Changes as the project evolves. |
| `docs/` | project root | Public documentation — what the system does, how it works, how to use it. |

**Rule:** Lesson learned from experience → `memory/`. Documentation of the system → `docs/`.

## The Four Doc Types (Diataxis)

| Type | Folder | Question it answers | Written for |
|---|---|---|---|
| Tutorial | `pipeline/tutorials/` | "How do I get started?" | Someone new, needs to learn by doing |
| How-To | `pipeline/how-to/` | "How do I do X?" | Someone who knows what they want |
| Reference | `pipeline/reference/` | "What exactly is Y?" | Someone who needs precise details |
| Explanation | `pipeline/explanation/` | "Why does this work this way?" | Someone who needs to understand deeply |
| ADR | `pipeline/adr/` | "Why was this decision made?" | Everyone — permanent record |

## How to Find What You Need

1. **Quick task** → `pipeline/NAVIGATION_MAP.md` — pick the closest goal, follow the route
2. **Need to understand** → `pipeline/explanation/` — read the relevant explanation doc
3. **Need exact details** → `pipeline/reference/` — look up the spec
4. **New to the project** → `docs/books/lead-gen-factory.md` — read the book start to finish
5. **AI agent** → Read `docs/index.md`, then `docs/graph/catalog.yaml`, then navigate

## Graph Navigation

The `docs/graph/` folder contains YAML files that map every doc to every other doc.
See `docs/graph/README.md` for how to use it.
