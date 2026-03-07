# How To: Run the Pipeline

**Goal:** Execute a lead research run and get a scored CSV.

## Minimal command

```bash
python -m src.main research --icp icp_examples/skillia_spain.md
```

## With a custom output path

```bash
python -m src.main research \
  --icp icp_examples/skillia_spain.md \
  --output outputs/leads_batch3.csv
```

## With a lower score threshold

If you want more leads (even weaker matches):

```bash
python -m src.main research --icp icp_examples/skillia_spain.md --min-score 4
```

## Inspect queries before committing

```bash
python -m src.main research --icp icp_examples/skillia_spain.md --dry-run
```

Stops after Stage 2. No Tavily or crawl4ai calls made.

## Debug a failing run

```bash
python -m src.main research --icp icp_examples/skillia_spain.md --verbose
```

Shows DEBUG logs from all agents and pipeline stages.

## Related
- CLI flags reference: `reference/cli-commands.md`
- First-run tutorial: `tutorials/first-run.md`
- Pipeline overview: `explanation/pipeline-overview.md`
