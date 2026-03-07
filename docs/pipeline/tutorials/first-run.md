# Tutorial: First Run

Get the pipeline producing real leads from scratch.

**Time:** ~10 minutes setup, ~5 minutes per run.
**Prerequisites:** Python 3.13+, a Tavily API key, an OpenRouter API key.

---

## Step 1: Install dependencies

```bash
python3.13 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

## Step 2: Configure environment

```bash
cp .env.example .env
```

Open `.env` and fill in your keys:

```
TAVILY_API_KEY=tvly-...
OPENROUTER_API_KEY=sk-or-...
```

All other values have sensible defaults. See `reference/env-vars.md` for the full list.

## Step 3: Validate your ICP (optional but recommended)

Before running the full pipeline, confirm the LLM correctly interprets your ICP:

```bash
python -m src.main validate-icp --icp icp_examples/skillia_spain.md
```

You'll see a summary table of parsed roles, size, industries, and geography.
If something looks wrong, edit the ICP file and re-run.

## Step 4: Dry run — inspect queries

```bash
python -m src.main research --icp icp_examples/skillia_spain.md --dry-run
```

This generates the 10 search queries the pipeline will use, but makes **no**
Tavily or crawl4ai calls. Inspect the queries — if they look off-target, your
ICP description may need more specificity.

## Step 5: Full run

```bash
python -m src.main research --icp icp_examples/skillia_spain.md
```

The pipeline will:
1. Parse the ICP
2. Generate 10 queries
3. Search Tavily in parallel
4. Filter snippets
5. Crawl relevant pages
6. Extract and score leads
7. Deduplicate
8. Write `leads_YYYYMMDD.csv`

Progress is printed to the terminal. The CSV is written when complete.

## Step 6: Open your leads

```bash
open leads_$(date +%Y%m%d).csv   # macOS
# or import into Google Sheets / Excel
```

## What's Next?

- Write your own ICP: `how-to/write-icp.md`
- Understand the pipeline: `explanation/pipeline-overview.md`
- Tune the model or thresholds: `how-to/change-llm-model.md`
