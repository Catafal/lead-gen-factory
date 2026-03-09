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

## Tier 1 — HR Broad Search (3 Parallel Queries)

HR/People roles have fragmented naming conventions. A single query like
`"HR Director" "CompanyName"` misses companies where the same role is called
"Head of People", "Chief People Officer", or "Responsable de Personas".

The fix: Tier 1 fires **3 parallel Tavily searches**, one per naming cluster:

| Cluster | Example titles |
|---------|---------------|
| People / Culture | Head of People, Chief People Officer, CPO, People Director |
| HR / Human Resources | HR Director, Human Resources Director, HR Manager |
| Talent / L&D / Spanish | Talent Director, Head of Talent, Director de Recursos Humanos, Responsable de Personas |

Query pattern per cluster:
```
"CompanyName" ("Head of People" OR "CPO" OR ...) linkedin.com/in
```

The three result sets are deduplicated by URL and fed into a **single LLM call**.
This triples coverage while using only one LLM call per company.

## The 3-Tier Fallback

A company matching the ICP may not have a dedicated HR person (common at 50-100
employees). Rather than shipping a lead with no contact, `contact_finder` tries
three tiers in order, stopping as soon as a match is found.

### Tier 1 — HR / People (`contact_tier = "hr"`)

Roles: all HR and People naming conventions (EN + ES). See cluster table above.
ICP roles from `icp.target_roles` are merged into Cluster A (deduped, capped at 4).

This is the highest-value contact: feels the pain daily, drives adoption, champions
the tool internally.

### Tier 2 — Operations (`contact_tier = "operations"`)

Roles: COO, VP Operations, Chief Operating Officer, VP People & Operations,
Director de Operaciones.

At 50-200 employees, the COO often owns the HR function. They care about operational
efficiency and org-level performance — a different angle than HR but still valid.

### Tier 3 — Leadership (`contact_tier = "leadership"`)

Roles: CEO, Founder, Co-founder, Managing Director, General Manager,
Director General, Cofundador/a.

At this company size, the CEO is involved in any meaningful tooling purchase.
Outreach needs a different pitch ("scale your people ops") vs HR or COO.

### No Contact Found (`contact_tier = null`)

All three tiers returned no results. The lead still ships (company data is valid)
but `first`, `last`, `linkedin` are empty. Pass 3 email enrichment (v2) can
still find a contact via Apollo domain search.

## LLM Prompt Design

The contact extraction prompt uses XML structure with few-shot examples **before**
the data (avoids the "lost in the middle" problem where LLMs underweight middle-context):

```
<rules>                    ← seniority priority, LinkedIn URL rules
<examples>                 ← 3 real-world positive + 1 negative example
<search_results>           ← actual Tavily snippets
```

Key rules baked into the prompt:
- **Seniority priority**: Chief/CPO > Director/Head > Manager/Coordinator
- **LinkedIn URL reconstruction**: handles 4 cases (full URL, path only, handle, partial)
- **No guessing**: if not explicitly stated, return `found: false`

## Why the Tier Is Stored in the CSV

`contact_tier` appears as a CSV column so whoever sends outreach knows immediately:
- **hr** → pitch around skills frameworks, L&D programs, employee development
- **operations** → pitch around operational efficiency, org performance metrics
- **leadership** → pitch around scaling people ops, retention, competitive advantage

Same product. Completely different message.

## Cost Profile

- Best case (HR found on Tier 1): **3 Tavily calls + 1 LLM call** per company
- Worst case (all tiers tried): **5 Tavily calls + 3 LLM calls** per company
- Typical: ~3.5 calls/company (most hit Tier 1 or 2)

The 3-call Tier 1 cost is the deliberate trade-off for much higher HR champion
coverage — observed improvement: from ~50% to ~90%+ contact rate on tested companies.

## Multi-Contact Mode

For companies that signal a structured People org (funded scale-ups, 100+ employees),
Pass 2 can find multiple contacts and emit one CSV row per person. Before running
the single-contact extraction, `should_multi_thread(company, icp)` evaluates a
5-dimension LLM rubric. If the average score meets `MULTI_THREAD_SCORE_THRESHOLD`
(default 6.0), `find_contacts_multi()` is called instead of `find_contact()`.

The Tavily snippet pool is shared — no extra searches. Only the LLM extraction
call changes (asks for all contacts ranked by seniority instead of the single best).

See `explanation/multi-contact-discovery.md` for full detail.

## Source Files

- `src/agents/contact_finder.py` — `find_contact()`, `find_contacts_multi()`,
  `should_multi_thread()`, `_fetch_hr_snippets()`, `_search_hr_broad()`, `_search_tier()`
- `src/pipeline/searcher.py` — `search_one()` used per cluster/tier
- `src/pipeline/deduplicator.py` — `_different_named_contacts()` multi-thread guard
- `src/schemas/lead.py` — `contact_tier` field

## Related

- Decision record: `adr/ADR-006-contact-tier-fallback.md`
- Multi-contact detail: `explanation/multi-contact-discovery.md`
- Multi-contact decision: `adr/ADR-013-multi-contact-discovery.md`
- Email enrichment (Pass 3): `explanation/email-enrichment.md`
- Lead schema reference: `reference/lead-schema.md`
- Pipeline overview: `explanation/pipeline-overview.md`
