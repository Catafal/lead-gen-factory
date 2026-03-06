<div align="center">
<pre>
██╗     ███████╗ █████╗ ██████╗      ██████╗ ███████╗███╗   ██╗
██║     ██╔════╝██╔══██╗██╔══██╗    ██╔════╝ ██╔════╝████╗  ██║
██║     █████╗  ███████║██║  ██║    ██║  ███╗█████╗  ██╔██╗ ██║
██║     ██╔══╝  ██╔══██║██║  ██║    ██║   ██║██╔══╝  ██║╚██╗██║
███████╗███████╗██║  ██║██████╔╝    ╚██████╔╝███████╗██║ ╚████║
╚══════╝╚══════╝╚═╝  ╚═╝╚═════╝      ╚═════╝ ╚══════╝╚═╝  ╚═══╝
███████╗ █████╗  ██████╗████████╗ ██████╗ ██████╗ ██╗   ██╗
██╔════╝██╔══██╗██╔════╝╚══██╔══╝██╔═══██╗██╔══██╗╚██╗ ██╔╝
█████╗  ███████║██║        ██║   ██║   ██║██████╔╝ ╚████╔╝
██╔══╝  ██╔══██║██║        ██║   ██║   ██║██╔══██╗  ╚██╔╝
██║     ██║  ██║╚██████╗   ██║   ╚██████╔╝██║  ██║   ██║
╚═╝     ╚═╝  ╚═╝ ╚═════╝   ╚═╝    ╚═════╝ ╚═╝  ╚═╝   ╚═╝
</pre>

<p align="center">
  <a href="https://www.python.org">
    <img src="https://img.shields.io/badge/python-3.12-blue.svg" alt="Python Version">
  </a>
  <a href="https://github.com/Catafal/lead-gen-factory/blob/main/LICENSE">
    <img src="https://img.shields.io/badge/license-CC%20BY--NC%204.0-lightgrey.svg" alt="License">
  </a>
</p>
</div>

> Automated B2B lead research pipeline — give it an ICP, get a scored CSV of qualified leads.

A headless CLI tool that takes an Ideal Customer Profile (ICP), searches the internet, crawls relevant pages, extracts structured lead data via LLM, scores ICP fit, deduplicates, and outputs a clean CSV — ready for outreach.

**Key Features:**

- 🔍 **Automated Research** — Searches the web using intelligent LLM-generated queries
- 🧠 **LLM-Powered Extraction** — Extracts structured lead data from raw web pages
- 📊 **ICP Scoring** — Scores each lead 0–10 against your Ideal Customer Profile
- 🔁 **Smart Dedup** — Fuzzy company name matching eliminates duplicates
- ⚡ **Async Pipeline** — Parallel search and crawl for speed
- 📁 **CSV Output** — Clean, structured output ready for CRM import

See [CHANGELOG.md](./CHANGELOG.md) for version history and release notes.

---

## Quick Start

### Installation

```bash
git clone https://github.com/Catafal/lead-gen-factory.git
cd lead-gen-factory

python -m venv .venv
source .venv/bin/activate      # macOS/Linux
# .venv\Scripts\activate       # Windows

pip install -r requirements.txt
playwright install chromium
```

### First-Time Setup

```bash
cp .env.example .env
# Edit .env with your API keys
```

You'll need:

- **[Tavily API Key](https://tavily.com)** — for web search (free tier: 1000 searches/month)
- **[OpenRouter API Key](https://openrouter.ai)** — for LLM inference

### Write Your ICP

Create a markdown file describing your Ideal Customer Profile. See [`icp_examples/skillia_spain.md`](icp_examples/skillia_spain.md) for a working example.

Your ICP should include these sections:

| Section        | Description                                   |
| -------------- | --------------------------------------------- |
| Target Roles   | Decision maker job titles to look for         |
| Company Size   | Employee range (e.g. "50 to 500 employees")   |
| Industries     | Verticals / sectors                           |
| Geography      | Countries, regions, cities                    |
| Buying Signals | Observable behaviors indicating they need you |
| Exclude        | Terms/types that disqualify a lead            |

### Run the Pipeline

```bash
# Full pipeline run
python -m src.main research --icp icp_examples/skillia_spain.md

# Inline ICP description
python -m src.main research --icp-text "HR Directors at 50-200 person tech companies in Spain"

# Dry run — generate search queries only, no API calls
python -m src.main research --icp icp_examples/skillia_spain.md --dry-run
```

Output is saved to `leads_YYYYMMDD.csv` by default (or specify `--output path/to/file.csv`).

---

## Pipeline Architecture

```
ICP markdown file
    ↓
🧠 ICP Parsing (free-text → structured Pydantic model)
    ↓
🔍 Query Generation (LLM → 8-12 search queries)
    ↓
🌐 Web Search (Tavily, async, parallel)
    ↓
🧹 Snippet Pre-filter (LLM heuristic → drop irrelevant)
    ↓
📄 Web Crawl (crawl4ai, async, parallel)
    ↓
🧠 Lead Extraction (LLM → structured LeadSchema)
    ↓
📊 ICP Scoring (LLM → 0-10 fit score + reasoning)
    ↓
🔁 Deduplication (fuzzy company name match @ 85% threshold)
    ↓
📁 CSV Output (filtered, sorted, ready for outreach)
```

See [`memory/architecture/`](memory/architecture/) for detailed architecture docs and design decisions.

---

## Output Schema

Each lead in the output CSV contains:

| Field            | Description                         | Required |
| ---------------- | ----------------------------------- | -------- |
| `Business`       | Company name                        | ✅       |
| `First`          | Decision maker first name           | ✅       |
| `Last`           | Decision maker last name            | ✅       |
| `Email`          | Champion email                      | ❌ (\*)  |
| `LinkedIn`       | Contact LinkedIn profile URL        | ✅       |
| `Website`        | Company website URL                 | ✅       |
| `Phone`          | Contact phone number                | ❌ (\*)  |
| `Date`           | Date lead was discovered (ISO 8601) | ✅       |
| `Place of Work`  | Company + city/country              | ✅       |
| `ICP Fit Score`  | 0–10 score of ICP match             | ✅       |
| `ICP Fit Reason` | LLM reasoning for the score         | ✅       |

> (\*) Email and Phone are intentionally left for manual enrichment or future integrations (e.g., Apollo, Hunter.io).

---

## CLI Reference

```
lead-gen-factory research
  --icp PATH         Path to ICP markdown file
  --icp-text TEXT    Inline ICP description (alternative to --icp)
  --output PATH      Output CSV path (default: leads_YYYYMMDD.csv)
  --dry-run          Generate queries only, no search/crawl
  --min-score INT    Minimum ICP Fit Score to include (default: 6)
  --verbose          Show detailed progress logs

lead-gen-factory validate-icp
  --icp PATH         Validate an ICP file without running the pipeline
```

---

## Tech Stack

| Component       | Tool                                                 |
| --------------- | ---------------------------------------------------- |
| Language        | Python 3.12                                          |
| CLI             | [Typer](https://typer.tiangolo.com)                  |
| Web Search      | [Tavily](https://tavily.com)                         |
| Web Crawl       | [crawl4ai](https://github.com/unclecode/crawl4ai)    |
| LLM Provider    | [OpenRouter](https://openrouter.ai) (via OpenAI SDK) |
| Default Model   | `google/gemini-2.0-flash-001`                        |
| Data Validation | [Pydantic v2](https://docs.pydantic.dev)             |
| Output          | pandas + CSV                                         |
| Deduplication   | [thefuzz](https://github.com/seatgeek/thefuzz)       |
| Terminal UI     | [Rich](https://rich.readthedocs.io)                  |

All versions are pinned in [`requirements.txt`](requirements.txt). See [`TECH_STACK.md`](TECH_STACK.md) for full details.

---

## Project Structure

```
lead-gen-factory/
├── src/
│   ├── main.py              # CLI entry point (typer)
│   ├── config.py            # All env/settings — single source of truth
│   ├── schemas/             # Pydantic models (data contracts)
│   │   ├── icp.py           # ICPInput schema
│   │   └── lead.py          # LeadSchema
│   ├── agents/              # LLM-powered pipeline stages
│   │   ├── icp_parser.py    # Free-text → structured ICP
│   │   ├── query_generator.py
│   │   ├── snippet_filter.py
│   │   ├── lead_extractor.py
│   │   └── icp_scorer.py
│   ├── pipeline/            # Orchestration layer
│   │   ├── searcher.py      # Tavily search (async)
│   │   ├── crawler.py       # crawl4ai crawl (async)
│   │   ├── deduplicator.py  # Fuzzy dedup
│   │   └── runner.py        # Full pipeline orchestrator
│   └── utils/
│       ├── output.py        # CSV writer + rich display
│       └── logging.py       # Logging config
├── tests/                   # Test suite
├── memory/                  # Architecture decisions & learnings
├── icp_examples/            # Example ICP files
└── docs/                    # Additional documentation
```

**Key rule:** Agents never call other agents. The pipeline layer orchestrates all inter-agent communication. See [`BACKEND_STRUCTURE.md`](BACKEND_STRUCTURE.md) for layer rules.

---

## Testing

```bash
python -m pytest tests/                    # All tests
python -m pytest tests/unit/               # Unit tests only
python -m pytest tests/integration/        # Integration tests
```

---

## Environment Variables

### Required

```bash
TAVILY_API_KEY=tvly-your-key-here          # Tavily web search
OPENROUTER_API_KEY=sk-or-your-key-here     # OpenRouter LLM inference
```

### Optional

```bash
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
DEFAULT_LLM_MODEL=google/gemini-2.0-flash-001
FALLBACK_LLM_MODEL=anthropic/claude-3-5-haiku
MAX_SEARCH_RESULTS=10
MAX_CONCURRENT_CRAWLS=5
LOG_LEVEL=INFO
```

See [`.env.example`](.env.example) for the complete template.

---

## Documentation

| Document                                           | Description                        |
| -------------------------------------------------- | ---------------------------------- |
| [`PRD.md`](PRD.md)                                 | Product requirements               |
| [`APP_FLOW.md`](APP_FLOW.md)                       | Pipeline flow (step-by-step)       |
| [`BACKEND_STRUCTURE.md`](BACKEND_STRUCTURE.md)     | Folder layout + layer rules        |
| [`TECH_STACK.md`](TECH_STACK.md)                   | Pinned dependencies + API keys     |
| [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) | Phased build order                 |
| [`memory/`](memory/)                               | Architecture decisions & learnings |

---

## Contributing

Contributions welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Add tests for new features
4. Submit a pull request

See [CONTRIBUTING.md](CONTRIBUTING.md) for code style, test requirements, PR process, and commit format.

---

## Troubleshooting

| Problem               | Solution                                                   |
| --------------------- | ---------------------------------------------------------- |
| Missing API keys      | Copy `.env.example` to `.env` and fill in your keys        |
| crawl4ai not working  | Run `playwright install chromium`                          |
| Tavily rate limiting  | Free tier: 1000/month — use `--dry-run` to test queries    |
| 0 leads found         | Check your ICP — try broader geography or role definitions |
| LLM extraction issues | Try `--verbose` to see prompts and responses               |

---

## Roadmap

- [x] Planning & architecture docs
- [ ] Core pipeline implementation
- [ ] Email/phone enrichment (Apollo/Hunter.io integration)
- [ ] Notion / Google Sheets export
- [ ] Scheduling / cron support
- [ ] Web UI dashboard

---

## Legal & Compliance

### Third-Party Software

This project uses various open-source dependencies. See [NOTICE](NOTICE) for complete third-party license information.

### License

This project is licensed under the **Creative Commons Attribution-NonCommercial 4.0 International (CC BY-NC 4.0)** — free to use and modify, but **not for commercial purposes**. See the [LICENSE](LICENSE) file for details.

### Security

For reporting security vulnerabilities, please see [SECURITY.md](SECURITY.md).

---

<p align="center">
  Built by <a href="https://github.com/Catafal">Jordi Catafal</a> for <strong>Skillia</strong>
</p>
