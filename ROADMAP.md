# Roadmap

This document tracks planned features and improvements. Items are roughly ordered by priority.
Community input welcome — open an issue or upvote existing ones.

## In Progress

- [ ] **Multi-model support** — let users choose any OpenRouter model via `lgf config set llm_model`
- [ ] **Batch ICP mode** — accept a folder of ICP files and run them sequentially

## Up Next

- [ ] **PyPI publish** — `pip install lead-gen-factory` / `pipx install lead-gen-factory`
- [ ] **MkDocs site** — render `docs/` on GitHub Pages (mkdocs-material)
- [ ] **HubSpot CRM sync** — append leads directly to HubSpot contacts via API
- [ ] **Airtable output** — alternative to Google Sheets for teams already on Airtable

## Backlog

- [ ] **Domain-based email inference** — pattern-match `{first}.{last}@{domain}` before hitting enrichment APIs
- [ ] **LinkedIn Sales Navigator scraping** — authenticated session crawl (careful: ToS)
- [ ] **Lead quality feedback loop** — mark leads as converted/bounced in sheet, feed back to scorer
- [ ] **Resume interrupted runs** — checkpoint after each company so partial runs aren't lost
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

---

Have a feature idea? [Open a feature request](https://github.com/Catafal/lead-gen-factory/issues/new?template=feature_request.md).
