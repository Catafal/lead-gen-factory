# CLI Commands Reference

Entry point: `python -m src.main`

## `research`

Run the full lead research pipeline.

```bash
python -m src.main research [OPTIONS]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--icp PATH` | Path | — | Path to ICP markdown file |
| `--icp-text TEXT` | str | — | Inline ICP description (mutually exclusive with `--icp`) |
| `--output / -o PATH` | str | `leads_YYYYMMDD.csv` | Output CSV path |
| `--dry-run` | flag | false | Generate queries only — no search, crawl, or LLM extraction |
| `--min-score INT` | int | from ICP | Override minimum ICP fit score threshold |
| `--verbose / -v` | flag | false | Show DEBUG logs |

**Examples:**

```bash
# Full run from ICP file
python -m src.main research --icp icp_examples/skillia_spain.md

# Inspect generated queries without making any network calls
python -m src.main research --icp icp_examples/skillia_spain.md --dry-run

# Inline ICP, custom output path, lower threshold
python -m src.main research \
  --icp-text "HR Directors at 50-200 person tech companies in Barcelona" \
  --output leads_batch2.csv \
  --min-score 5

# Verbose for debugging
python -m src.main research --icp icp_examples/skillia_spain.md --verbose
```

## `validate-icp`

Parse and display an ICP without running the pipeline. Useful for confirming
the LLM correctly interpreted your ICP before committing to a full run.

```bash
python -m src.main validate-icp [OPTIONS]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--icp PATH` | Path | — | Path to ICP markdown file |
| `--icp-text TEXT` | str | — | Inline ICP description |
| `--verbose / -v` | flag | false | Show DEBUG logs |

**Example:**

```bash
python -m src.main validate-icp --icp icp_examples/skillia_spain.md
```

## Exit Codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Error (missing args, API failure, no leads found) |

## Output Channels

| Channel | Content |
|---|---|
| stderr | Progress messages, rich tables, warnings |
| file | CSV lead output |

stdout is intentionally empty — this makes the tool pipe-friendly for agents.

## Related
- Environment variables: `reference/env-vars.md`
- First-run tutorial: `tutorials/first-run.md`
- How to run: `how-to/run-pipeline.md`
