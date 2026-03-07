# Contact Discovery

Pass 2 of the pipeline. For each company found in Pass 1, find the right person
to contact and their LinkedIn profile URL.

## The Core Insight: Snippets Over Crawling

LinkedIn profile pages are auth-walled — crawl4ai cannot access them without login.
But Tavily's search index stores a snippet of each profile that looks like:

```
"Ana García · HR Director at TechCorp SL · Barcelona · linkedin.com/in/anagarcia"
```

Everything we need (first name, last name, title, URL) is in the snippet.
We never load the profile page itself.

Query pattern used:
```
site:linkedin.com/in/ ("HR Director" OR "Head of People") "CompanyName"
```

Tavily returns up to 3 snippets for this query. One LLM call reads all 3
and extracts the best match.

## The 3-Tier Fallback

A company matching the ICP may not have a dedicated HR person (common at 50-100
employees). Rather than shipping a lead with no contact, `contact_finder` tries
three tiers in order, stopping as soon as a match is found.

### Tier 1 — HR / People (`contact_tier = "hr"`)

Roles from `icp.target_roles` (the ICP defines what "champion" means).
Examples: HR Director, Head of People, L&D Manager, People Operations.

This is the highest-value contact: feels the pain daily, drives adoption, champions
the tool internally.

### Tier 2 — Operations (`contact_tier = "operations"`)

Roles: COO, VP Operations, Chief Operating Officer, VP People & Operations.

At 50-200 employees, the COO often owns the HR function. They care about operational
efficiency and org-level performance — a different angle than HR but still valid.

### Tier 3 — Leadership (`contact_tier = "leadership"`)

Roles: CEO, Founder, Co-founder, Managing Director, General Manager.

At this company size, the CEO is involved in any meaningful tooling purchase.
Outreach needs a different pitch ("scale your people ops") vs HR or COO.

### No Contact Found (`contact_tier = null`)

All three tiers returned no results. The lead still ships (company data is valid)
but `first`, `last`, `linkedin` are empty. Manual enrichment is needed.

## Why the Tier Is Stored in the CSV

`contact_tier` appears as a CSV column so whoever sends outreach knows immediately:
- **hr** → pitch around skills frameworks, L&D programs, employee development
- **operations** → pitch around operational efficiency, org performance metrics
- **leadership** → pitch around scaling people ops, retention, competitive advantage

Same product. Completely different message.

## Cost Profile

- Best case (HR found on Tier 1): 1 Tavily call + 1 LLM call per company
- Worst case (all tiers tried): 3 Tavily calls + 3 LLM calls per company
- Typical: ~1.5 calls per company (most companies hit Tier 1 or 2)

## Source Files

- `src/agents/contact_finder.py` — the agent
- `src/pipeline/searcher.py` — `search_one()` used per tier
- `src/schemas/lead.py` — `contact_tier` field

## Related

- Decision record: `adr/ADR-006-contact-tier-fallback.md`
- Lead schema reference: `reference/lead-schema.md`
- Pipeline overview: `explanation/pipeline-overview.md`
