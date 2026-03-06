# Decision: CSV Output (No Database) for MVP

**Date:** 2026-03-06  
**Status:** Accepted  
**Tags:** `decision`, `output`, `mvp`

## Context

Lead data needs to be stored/exported after a pipeline run. Options considered:

- SQLite / PostgreSQL database
- CSV file
- Notion / Google Sheets API

## Decision

**Output leads to CSV files only.** No database for MVP.

## Rationale

1. **Zero infrastructure** — No database to set up, migrate, or maintain.
2. **Portable** — CSV files can be opened in Excel, Google Sheets, imported into CRMs.
3. **Simple** — pandas `to_csv()` is one line. No ORM, no migrations.
4. **Sufficient for use case** — Runs are manual and infrequent (batch of leads when needed). No need for querying or relations.

## Trade-offs

- **No cross-run dedup** — Each run is independent. The same lead could appear in multiple CSVs. Acceptable for now.
- **No querying** — Can't search past leads without opening files. Will need a DB if usage scales.
- **No incremental append** — Each run creates a new file. Could merge manually or add append mode later.

## Future Path

If we ever need cross-run dedup or lead history, migrate to SQLite first (stays local, zero-infra), then PostgreSQL if multi-user.
