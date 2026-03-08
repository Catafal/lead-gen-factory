# ADR-010: Google Sheets CRM Synchronization

## Status

Accepted

## Context

After each pipeline run, leads live only in a local CSV file. Sharing them with a sales
team, tracking outreach status, and avoiding re-contacting the same person all require
a persistent, collaborative store.

Options considered:

- **Notion database** — API is complex (typed properties, nested blocks), requires a
  custom integration build and ongoing maintenance.
- **Airtable** — nice API but requires a paid seat for multi-user use.
- **HubSpot / Salesforce** — heavyweight CRMs; overkill at this stage.
- **Google Sheets** — already used by the target team for their existing lead tracking.
  No migration cost. Simple row append model. gspread has a mature Python SDK.

The team already maintains a Google Sheet with a specific column layout, including
metadata columns (`Total:`, `Lead Sourcer`) before the data columns. This means the
column position of `Business` is not column A — it varies and must be resolved from
the header row at runtime.

## Decision

Implement `CRMSync` — a class that connects to the target Google Sheet via OAuth 2.0
and appends only net-new leads after each run.

### Authentication

OAuth 2.0 Desktop App flow via `gspread.oauth()`:

- First call: opens a browser tab for one-time user authorization
- Token cached at `~/.config/gspread/authorized_user.json`, auto-refreshed
- All subsequent calls are silent — no user interaction required

Chosen over Service Account auth because the target sheet is a personal Google account
(not a Google Workspace), which makes service account sharing cumbersome.

### Deduplication before write

Two signals, either of which skips a lead:

| Signal       | Logic                                                 | Rationale                                 |
| ------------ | ----------------------------------------------------- | ----------------------------------------- |
| Company name | Fuzzy match (threshold 85, same as `deduplicator.py`) | Handles "Acme Corp" vs "Acme Corporation" |
| LinkedIn URL | Exact set membership                                  | A URL either matches or it doesn't        |

This is intentionally conservative: it's better to skip an existing lead than to create
a duplicate row that confuses the sales team.

### Write strategy

`gspread.append_rows()` was tried first. It requires the Sheets API to auto-detect the
table range, which placed data in the wrong columns when the sheet had irregular
headers (`Total:`, `Lead Sourcer`) before `Business`.

Replaced with `sheet.update(start_cell, rows)` using an explicit `A1` address
(`gspread.utils.rowcol_to_a1(next_row, biz_col)`). This is immune to irregular
headers and ensures data always lands in the right column.

### Column resolution

The sheet's `Business` column index is read from the header row **once in `__init__`**
and stored. All subsequent reads (`load_existing`) and writes (`append_leads`) use the
same resolved index — no repeated header parsing.

### Failure isolation

CRM sync is explicitly non-blocking. If it fails for any reason (auth error, wrong tab
name, network timeout), the pipeline logs a warning and exits successfully. The local
CSV is already written at that point — no leads are lost.

```python
try:
    crm.append_leads(new_leads)
except Exception as exc:
    console.print(f"[yellow]CRM sync skipped: {exc}[/yellow]")
    # pipeline continues — CSV already written
```

## Columns Written

The following columns are appended in this order, starting at the `Business` column:

| Column             | Source                                  |
| ------------------ | --------------------------------------- |
| Business           | `lead.business`                         |
| Champion Full name | `f"{lead.first} {lead.last}"` (derived) |
| First              | `lead.first`                            |
| Last               | `lead.last`                             |
| Champion(s) Email  | `lead.email`                            |
| LinkedIn           | `lead.linkedin`                         |
| Job Position       | `lead.job_position`                     |
| ICP Score          | `"{score} — {reason}"`                  |
| Website            | `lead.website`                          |
| Phone              | `lead.phone`                            |
| Date               | `lead.date`                             |

The column names must match the actual Google Sheet header exactly. If the sheet
header changes, update `_CRM_COLUMNS` in `crm_sync.py`.

## Alternatives Considered

- **`append_rows()` with auto-detect**: Tried first, broke on irregular headers.
  Replaced with explicit `update()`.
- **Service Account auth**: Requires adding the service account email as a sheet
  collaborator. Awkward for personal Google accounts; OAuth Desktop flow is simpler.
- **POST after every lead**: Would result in N API calls per run. Batching all rows
  into one `update()` call is more efficient and stays within rate limits.

## Consequences

### Positive

- Sales team sees new leads automatically after each run — no CSV import step
- Dedup prevents duplicate rows even when the same company appears across runs
- Opt-in via `GOOGLE_SHEET_ID` — zero configuration change for users that don't need it
- Failure never blocks the pipeline — leads are always saved to CSV

### Negative

- First run requires browser authorization (one-time; token is then cached)
- Column names in `_CRM_COLUMNS` must stay in sync with the actual sheet header
- `gspread`, `thefuzz`, `python-levenshtein` are new dependencies

## Dependencies Added

```
gspread
thefuzz[speedup]      # (or python-levenshtein separately)
```

## Related

- Implementation: `src/pipeline/crm_sync.py`
- CLI integration: `src/main.py` → `_sync_to_crm()`
- Env vars: `reference/env-vars.md` (Google Sheets section)
- Setup guide: `how-to/setup-google-sheets.md`
- Fuzzy dedup: `adr/ADR-004-fuzzy-dedup.md`
