# How to Set Up Google Sheets CRM Sync

After each pipeline run, Lead Gen Factory can automatically push net-new leads to a
Google Sheet. This is opt-in — nothing changes if you don't set it up.

## Prerequisites

- A Google account with a Google Sheet you want to use as your CRM
- Python dependencies installed: `pip install -r requirements.txt`

---

## Step 1 — Create an OAuth 2.0 Client in Google Cloud Console

1. Go to [console.cloud.google.com](https://console.cloud.google.com/)
2. Create a new project (or select an existing one)
3. Enable the **Google Sheets API**:
   - APIs & Services → Enable APIs & Services → search "Google Sheets API" → Enable
4. Create credentials:
   - APIs & Services → Credentials → **Create Credentials** → OAuth 2.0 Client ID
   - Application type: **Desktop app**
   - Name: anything (e.g. "lead-gen-factory")
5. Download the JSON file → rename it `client_secret.json`
6. Place `client_secret.json` in the project root (it's already in `.gitignore`)

> **Note:** You will also need to add your Google account as a test user under
> "OAuth consent screen → Test users" if your app is in testing mode.

---

## Step 2 — Get Your Sheet ID

Open your Google Sheet. The URL looks like:

```
https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms/edit
```

The Sheet ID is the string between `/d/` and `/edit`:

```
1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms
```

---

## Step 3 — Configure `.env`

Add these lines to your `.env` file:

```bash
GOOGLE_SHEET_ID=1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms
GOOGLE_SHEET_TAB=Sheet1          # tab label at the bottom of the sheet
GOOGLE_CREDENTIALS_PATH=client_secret.json
```

`GOOGLE_SHEET_TAB` must match the tab label **exactly** (case-sensitive).

---

## Step 4 — Authorize on First Run

Run the pipeline as normal:

```bash
python -m src.main research --icp icp_examples/skillia_spain.md
```

**On the first run only**, a browser tab will open asking you to authorize the app
to access your Google Sheets. Click "Allow".

The token is saved to `~/.config/gspread/authorized_user.json` and auto-refreshed.
All subsequent runs are fully silent.

---

## How the Sync Works

After the CSV is written, the pipeline:

1. Loads all existing rows from the sheet
2. Filters leads already in the sheet:
   - Company name: fuzzy match (threshold 85) — handles "Acme Corp" vs "Acme Corporation"
   - LinkedIn URL: exact match
3. Appends only net-new leads, starting immediately after the last row in the `Business` column

The sync is **best-effort**: if it fails (wrong tab name, auth error, network timeout),
a warning is printed but the pipeline exits successfully. Your CSV is already saved.

---

## Expected Sheet Layout

The sheet must have a header row with at least these two columns:

| Column   | Name in header |
| -------- | -------------- |
| Company  | `Business`     |
| LinkedIn | `LinkedIn`     |

The columns don't need to be in any specific position — Lead Gen Factory reads the
header row and resolves column positions dynamically.

The following columns are written per lead:

```
Business | Champion Full name | First | Last | Champion(s) Email
LinkedIn | Job Position | ICP Score | Website | Phone | Date
```

---

## Troubleshooting

**"Required column not found in sheet header"**
→ Your sheet header doesn't have a `Business` or `LinkedIn` column. Check spelling
and case. The names must match exactly.

**"CRM sync skipped: ..."**
→ An error occurred during sync. The leads are still in your CSV. Check:

- `GOOGLE_SHEET_ID` is correct (copy from the URL)
- `GOOGLE_SHEET_TAB` matches the tab label exactly
- `client_secret.json` path is correct and the file exists

**Browser tab doesn't open on first run**
→ Check that you added your Google account as an OAuth test user in Google Cloud Console.

**Data lands in wrong columns**
→ Ensure `Business` and `LinkedIn` column headers in your sheet match exactly. The
sync uses `update()` anchored to the resolved `Business` column position, not `append_rows()`.

---

## Disabling Sync

Leave `GOOGLE_SHEET_ID` empty in `.env`:

```bash
GOOGLE_SHEET_ID=
```

The CRM sync step is silently skipped. No other behavior changes.

---

## Related

- Decision record: `adr/ADR-010-google-sheets-crm.md`
- Env vars reference: `reference/env-vars.md`
- Implementation: `src/pipeline/crm_sync.py`
