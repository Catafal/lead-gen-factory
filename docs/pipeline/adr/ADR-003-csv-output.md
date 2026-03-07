# ADR-003: CSV as Output Format (Not Database)

## Status
Accepted

## Context
The pipeline produces a list of structured leads that need to be reviewed by a
human before outreach. We needed to decide where and how to store them.

## Decision
Write leads to a date-stamped CSV file (`leads_YYYYMMDD.csv`). No database.

## Alternatives Considered
- **Supabase/Postgres**: Durable, queryable, dedup across runs. But adds
  infra dependency, schema migrations, and connection config for an MVP tool
  used manually once or twice a week.
- **Notion database**: Visible in the team's workspace. But requires Notion API
  integration and adds a failure mode (Notion down = no output).
- **JSON file**: More machine-readable than CSV. But CSV opens directly in
  Excel/Sheets, which is where outreach happens.

## Consequences

### Positive
- Zero infra — works offline, no accounts needed beyond API keys
- CSV opens immediately in Excel or Google Sheets for outreach
- Easy to attach to email or share with non-technical team members

### Negative
- No dedup across runs — if the pipeline is run twice, the same lead may appear
  in two CSV files (mitigated by within-run fuzzy dedup in Stage 8)
- No querying or filtering after the fact beyond spreadsheet tools

## Related
- Lead schema: `reference/lead-schema.md`
- Output code: `src/utils/output.py`
