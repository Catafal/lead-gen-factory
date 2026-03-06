# ADR Registry

All architectural decision records for the Lead Gen Factory pipeline.
Never delete an ADR — only supersede with a newer one.

| # | Title | Status | One-line summary |
|---|---|---|---|
| ADR-000 | Template | complete | Blank template for new ADRs |
| ADR-001 | OpenRouter over direct APIs | planned | [TODO] |
| ADR-002 | Markdown ICP over JSON | planned | [TODO] |
| ADR-003 | CSV output for MVP | planned | [TODO] |
| ADR-004 | Fuzzy dedup strategy | planned | [TODO] |

## How to Add an ADR

1. Copy `ADR-000-template.md` to `ADR-XXX-short-title.md`
2. Fill in all sections — especially **Alternatives Considered**
3. Set status to `Proposed`
4. Add a row to this registry
5. Add an entry to `docs/graph/catalog.yaml`
6. Add an edge in `docs/graph/edges.yaml` linking it to the explanation doc it relates to
7. Get it reviewed, then change status to `Accepted`
