# Product Requirements Document — Lead Gen Factory

## Problem Statement
Skillia's sales team needs a repeatable, scalable way to find qualified B2B leads
that match a defined Ideal Customer Profile (ICP). Manual research is slow and
inconsistent. This tool automates the research pipeline from ICP → structured lead list.

## Users
- Primary: Jordi / Skillia sales team
- Usage pattern: Run manually when a new batch of leads is needed
- Technical level: Comfortable running CLI commands

## Core Use Case
1. User defines an ICP (JSON file)
2. Tool researches the internet for matching companies and decision makers
3. Tool outputs a CSV of structured leads ready for outreach

## Required Lead Fields (MVP — non-negotiable)
| Field         | Description                              | Required |
|---------------|------------------------------------------|----------|
| Business      | Company name                             | ✅       |
| First         | Decision maker first name                | ✅       |
| Last          | Decision maker last name                 | ✅       |
| Email         | Champion email                           | ❌ (later) |
| LinkedIn      | Contact LinkedIn profile URL             | ✅       |
| Website       | Company website URL                      | ✅       |
| Phone         | Contact phone number                     | ❌ (later) |
| Date          | Date lead was discovered (ISO 8601)      | ✅       |
| Place of Work | Company + city/country                   | ✅       |
| ICP Fit Score | 0–10 score of ICP match                  | ✅       |
| ICP Fit Reason| LLM reasoning for the score              | ✅       |

## ICP Input Format
A free-text Markdown file (or short description string) passed via CLI.
The LLM reads and interprets it — no rigid JSON schema to maintain.

**Required sections (must be present in any ICP file):**
| Section          | Description                                              |
|------------------|----------------------------------------------------------|
| Target Roles     | Decision maker job titles to look for                    |
| Company Size     | Employee range (e.g. "50 to 500 employees")              |
| Industries       | Verticals / sectors                                      |
| Geography        | Countries, regions, cities                               |
| Buying Signals   | Observable behaviors indicating they need Skillia        |
| Exclude          | Terms/types that disqualify a lead                       |

**Example:** See `icp_examples/skillia_spain.md`

**Usage:**
```bash
python -m src.main research --icp icp_examples/skillia_spain.md
# or pass inline description
python -m src.main research --icp-text "HR Directors at 50-200 person tech companies in Spain"
```

## Pipeline Stages
1. **Query Generation** — LLM generates 8–12 targeted search queries from ICP
2. **Web Search** — Tavily runs queries in parallel, returns URLs + snippets
3. **Pre-filter** — LLM heuristic eliminates irrelevant snippets (saves crawl quota)
4. **Web Crawl** — crawl4ai fetches full page content from filtered URLs
5. **Lead Extraction** — LLM extracts structured lead from page content
6. **ICP Scoring** — LLM scores each lead 0–10 against the ICP
7. **Deduplication** — Fuzzy company name match removes duplicates
8. **Output** — CSV file with leads scoring ≥ min_fit_score

## MVP Scope (what is NOT in scope)
- Email/phone enrichment (manual or future Apollo/Hunter integration)
- Web UI or dashboard
- Database storage (CSV is sufficient for MVP)
- Scheduling / cron (run manually for now)
- Outreach automation

## Success Criteria
- Given an ICP, produces ≥ 20 unique, scored leads per run
- Each lead has Business, First, Last, LinkedIn, Website, Date, Place of Work
- ICP Fit Score ≥ 6 for all output leads
- Full pipeline completes in < 5 minutes for a standard ICP

## Assumptions Made (gaps filled)
- Skillia's ICP = HR/L&D decision makers at 50–500 person tech/scaleup companies in Spain
- OpenRouter is the LLM provider (already used in Skillia stack)
- Output is CSV; Notion export can be added later if needed
- No scheduled runs in MVP — manual execution only
