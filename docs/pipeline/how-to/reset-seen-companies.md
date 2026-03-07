# How to Reset or Manage Seen Companies

The pipeline tracks all discovered companies in `seen_companies.json` to avoid
re-processing them on future runs. This guide covers common operational tasks.

## Reset Everything (Start Fresh)

```bash
rm seen_companies.json
```

The next run will recreate the file from scratch.

## Remove One Company (Re-research It)

Open `seen_companies.json` and delete the relevant line:

```json
[
  "acme corp",
  "beta technologies sl",
  "capchase"        ← delete this line to re-research Capchase
]
```

Save the file. The next run will include that company in Pass 2.

## Use a Different File Per ICP

Set `SEEN_COMPANIES_PATH` in `.env` to use separate seen-files for different markets:

```env
# .env
SEEN_COMPANIES_PATH=seen_companies_spain_hr.json
```

Useful when running multiple ICPs (e.g. Spain HR Directors vs. France CFOs)
and you want independent dedup histories.

## Share Seen File Across a Team

Set `SEEN_COMPANIES_PATH` to an absolute path on a shared drive:

```env
SEEN_COMPANIES_PATH=/shared/lead-gen/seen_companies.json
```

Prevents two team members from processing the same companies simultaneously.

## Inspect the File

```bash
cat seen_companies.json | python3 -m json.tool | head -20
```

The file is a plain JSON array of lowercased company names. Every entry is
a company that has already been through Pass 2 contact discovery.

## When to Reset

- You want to re-run the full pipeline with updated queries
- It's been more than 3 months and some companies may have new HR hires
- The file has grown very large (>1000 entries) and you want to prune it

## Related

- Decision record: `adr/ADR-007-cross-run-dedup.md`
- Deduplication explained: `explanation/deduplication.md`
- Config reference: `reference/env-vars.md`
