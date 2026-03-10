# CLI Commands Reference

Entry point: `lgf` (after `pip install -e .`) or `python -m src.main` (dev mode).

---

## `lgf init`

First-time setup wizard. Creates `~/.lgf/` and writes API keys to `~/.lgf/.env`.
Safe to re-run — prompts before overwriting existing config.

```bash
lgf init
```

Run once after cloning or installing. After `init`, all `lgf` commands work from
any directory without a local `.env` file.

---

## `lgf doctor`

Color-coded health check. Verifies API keys are set and makes one live call to
each configured service to confirm connectivity.

```bash
lgf doctor
```

Exit 0 if required checks (Tavily, OpenRouter) pass. Exit 1 otherwise.
Optional services (Firecrawl, Apollo, Hunter, Google Sheets) show `⚠` warnings only.

---

## `lgf update`

Update lgf to the latest version. Delegates to `pipx upgrade lead-gen-factory`.
If pipx is not on PATH or the package was not installed via pipx, prints manual
update instructions for editable installs.

```bash
lgf update
```

Exit 0 on successful upgrade. Exit 1 if pipx is missing or upgrade fails (manual
instructions are printed in both cases).

---

## `lgf profile`

Manage saved ICP profiles in `~/.lgf/profiles/`. Profiles are plain markdown files
reusable across runs — no need to pass `--icp <path>` every time.

```bash
lgf profile add <name> --icp <file>   # save/overwrite a profile
lgf profile list                      # list all saved profiles
lgf profile remove <name>             # delete a profile
```

**Examples:**

```bash
lgf profile add spain-hr --icp icp_examples/skillia_spain.md
lgf profile list
lgf research --profile spain-hr --focus "Series B+ only"
lgf profile remove spain-hr
```

---

## `lgf research`

Run the full lead research pipeline: ICP → search → crawl → extract → score → CSV.

```bash
lgf research [OPTIONS]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--icp PATH` | Path | — | Path to ICP markdown file |
| `--icp-text TEXT` | str | — | Inline ICP description (mutually exclusive with `--icp`) |
| `--profile NAME` | str | — | Load ICP from a saved profile (`~/.lgf/profiles/<name>.md`) |
| `--focus TEXT` | str | — | Extra constraint prepended with highest priority (combines with any ICP source) |
| `--output / -o PATH` | str | `leads_YYYYMMDD.csv` | Output CSV path |
| `--dry-run` | flag | false | Generate queries only — no search, crawl, or LLM extraction |
| `--min-score INT` | int | from ICP | Override minimum ICP fit score threshold |
| `--model TEXT` | str | `DEFAULT_LLM_MODEL` | Override LLM model for this run only (any OpenRouter model ID). Does **not** change saved config. |
| `--verbose / -v` | flag | false | Show DEBUG logs |

### ICP input sources (pick one)

```bash
lgf research --icp icp_examples/skillia_spain.md          # from file
lgf research --icp-text "HR Directors in Spain"           # inline
lgf research --profile spain-hr                           # from saved profile
```

### `--focus` — narrow a run without rewriting the ICP

`--focus` prepends a `## FOCUS CONSTRAINT (HIGHEST PRIORITY)` section to the ICP text.
The LLM treats it as an override for the fields it mentions; unmentioned fields
keep their ICP values. Works with all three ICP sources.

```bash
# Narrow to marketing agencies without changing the ICP file
lgf research --icp icp_examples/skillia_spain.md --focus "marketing agencies only"

# Restrict a saved profile to a specific city
lgf research --profile spain-hr --focus "Madrid only, no Barcelona"

# Combine profile + focus + dry-run to preview queries before a real run
lgf research --profile spain-hr --focus "fintech only" --dry-run
```

### `--model` — try a different LLM without changing config

`--model` overrides `DEFAULT_LLM_MODEL` **in memory only** for the duration of the run.
The config file on disk is unchanged — the next run without `--model` uses the original default.
The banner shows the active model so you always know which model a run used.

```bash
# Try Claude Opus for higher scoring quality on one run
lgf research --icp icp_examples/skillia_spain.md --model "anthropic/claude-opus-4"

# Dry-run to preview with a specific model (banner shows the override)
lgf research --icp icp_examples/skillia_spain.md --dry-run --model "anthropic/claude-3-5-sonnet"

# Config is unchanged after the run
lgf config | grep model   # → still shows original DEFAULT_LLM_MODEL
```

Any model ID accepted by OpenRouter works. See [openrouter.ai/models](https://openrouter.ai/models)
for the full list. Price and latency vary — `google/gemini-2.0-flash-001` (default) is
the fastest and cheapest for batch workloads.

**Examples:**

```bash
# Full run from file
lgf research --icp icp_examples/skillia_spain.md

# Dry-run: inspect generated queries without any network calls
lgf research --icp icp_examples/skillia_spain.md --dry-run

# Custom output, lower threshold
lgf research --icp-text "HR Directors at 50-200 person tech companies in Barcelona" \
  --output leads_batch2.csv \
  --min-score 5

# Override model for one run (does not change saved config)
lgf research --icp icp_examples/skillia_spain.md --model "anthropic/claude-opus-4"

# Verbose for debugging rate limits or LLM errors
lgf research --icp icp_examples/skillia_spain.md --verbose
```

---

## `lgf validate-icp`

Parse and display an ICP without running the pipeline. Confirms the LLM
correctly interpreted your ICP before committing to a full run.

```bash
lgf validate-icp [OPTIONS]
```

| Flag | Type | Default | Description |
|---|---|---|---|
| `--icp PATH` | Path | — | Path to ICP markdown file |
| `--icp-text TEXT` | str | — | Inline ICP description |
| `--focus TEXT` | str | — | Extra constraint (same as `research --focus`) |
| `--verbose / -v` | flag | false | Show DEBUG logs |

**Examples:**

```bash
lgf validate-icp --icp icp_examples/skillia_spain.md

# Preview combined ICP + focus interpretation before a real run
lgf validate-icp --icp icp_examples/skillia_spain.md --focus "fintech companies"
```

---

## Exit Codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Error (missing args, API failure, no leads found, doctor checks failed) |

## Output Channels

| Channel | Content |
|---|---|
| stderr | Progress messages, rich tables, warnings |
| file | CSV lead output (`leads_YYYYMMDD.csv`) |

stdout is intentionally empty — this makes the tool pipe-friendly for agents.

## Related

- Environment variables: `reference/env-vars.md`
- First-run tutorial: `tutorials/first-run.md`
- How to run: `how-to/run-pipeline.md`
