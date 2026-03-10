# Roadmap

This document tracks planned features and improvements. Items are roughly ordered by priority.
Community input welcome — open an issue or upvote existing ones.

## Up Next

- [ ] **PyPI publish** — `pip install lead-gen-factory` / `pipx install lead-gen-factory` without needing the git URL
- [ ] **Batch ICP mode** — accept a folder of ICP files and run them sequentially, one CSV per ICP
- [ ] **Domain-based email inference** — pattern-match `{first}.{last}@{domain}` before hitting enrichment APIs (saves Apollo/Hunter credits)
- [ ] **HubSpot CRM sync** — append leads directly to HubSpot contacts via API
- [ ] **Airtable output** — alternative to Google Sheets for teams already on Airtable

## Backlog

- [ ] **LinkedIn Sales Navigator scraping** — authenticated session crawl (careful: ToS)
- [ ] **Lead quality feedback loop** — mark leads as converted/bounced in sheet, feed back to scorer
- [ ] **Webhook output** — POST leads to any HTTP endpoint as they're found (streaming mode)
- [ ] **Docker image** — `docker run ghcr.io/catafal/lead-gen-factory lgf research ...`
- [ ] **Windows support** — currently macOS/Linux only (crawl4ai/playwright constraint)

## Done

- [x] Tavily search with LLM-generated queries
- [x] crawl4ai + Firecrawl fallback crawler
- [x] Structured LLM extraction via OpenRouter
- [x] Multi-tier contact discovery (role → HR → enrichment)
- [x] Apollo.io v1 + v2 + Hunter.io email enrichment
- [x] ICP scoring with weighted rubric (0–10)
- [x] Fuzzy cross-run deduplication (thefuzz, 85% threshold)
- [x] Google Sheets CRM sync with pre-run dedup
- [x] `lgf init` onboarding wizard
- [x] `lgf doctor` health check
- [x] `lgf config set/get` for all settings
- [x] Snippet pre-filter to skip irrelevant pages before crawling
- [x] Parallel extraction (asyncio)
- [x] Exponential backoff on Firecrawl 429 rate-limits
- [x] `pipx install git+https://...` global install
- [x] Claude Code `lgf` skill for AI-assisted lead research
- [x] MkDocs documentation site auto-deployed to GitHub Pages
- [x] API credit tracking — Tavily / Apollo / Hunter usage shown after each run
- [x] Resume interrupted runs — checkpoint after each company in Pass 2, resumes on next run
- [x] `--model` flag — override LLM model per run without changing saved config
- [x] `lgf update` command — upgrades via pipx, falls back to manual instructions
- [x] Update notifications — checks GitHub releases once per 24h, shows notice if behind
- [x] v0.2.0 released — full GitHub Release with changelog and dist packages

---

Have a feature idea? [Open a feature request](https://github.com/Catafal/lead-gen-factory/issues/new?template=feature_request.md).
