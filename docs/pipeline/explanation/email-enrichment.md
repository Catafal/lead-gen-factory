# Email Enrichment (Pass 3)

Pass 3 of the pipeline. Runs after score filtering and attempts to fill `lead.email`
for every qualified lead that has a company domain.

## Why a Separate Pass

Email enrichment is deliberately kept out of Pass 2. Pass 2 runs on all companies
(including ones that will be filtered out by score). Spending API credits on leads
that don't make the quality threshold would waste both money and rate-limit quota.

By running Pass 3 only on `final_leads` (score ≥ `min_fit_score`), credit spend is
strictly proportional to output quality.

## Two Strategies

Two implementations exist side by side. The active one is selected via `.env`:

```bash
APOLLO_ENRICHER_VERSION=v1   # default
APOLLO_ENRICHER_VERSION=v2   # smarter, role-based
```

### v1 — Match by Name

`src/agents/email_enricher.py`

Uses the contact name already found by Pass 2 to call Apollo `/people/match`.
Falls back to Hunter.io if Apollo finds nothing.

```
(first, last, domain, linkedin)  →  Apollo /people/match  →  email
                                 ↘ (if Apollo misses)
                                    Hunter /email-finder   →  email
```

**When it works well:** Pass 2 found a named contact with a LinkedIn URL.
Apollo treats LinkedIn URL as a near-exact match key — high confidence, 1 credit.

**When it struggles:** Pass 2 found a low-level contact (HR Business Partner),
or the name from Tavily snippets has a typo or partial form that Apollo doesn't match.

**Requires:** `first` + `last` on the lead (leads with no contact are skipped).

### v2 — Search-First

`src/agents/email_enricher_v2.py`

Bypasses Pass 2's contact name entirely. Asks Apollo: "who is the HR/People champion
at this domain?" — then enriches that person by Apollo ID.

```
domain  →  Apollo /mixed_people/search       (free — no credits)
           filter: ICP titles + c_suite/director seniority
           filter: contact_email_status = verified or guessed
        →  pick best result (Apollo ranks by relevance)
        →  Apollo /people/bulk_match (by ID)  (1 credit)  →  email + name + title + linkedin
        ↘ (if Apollo finds nobody or no domain)
           Hunter /email-finder               →  email
```

**When it works well:** Apollo has the company in its database. v2 finds the most
senior HR/People contact Apollo knows about — regardless of who Pass 2 found via
Tavily. This is how you get to the CPO instead of the HR Coordinator.

**When it struggles:** Small Spanish companies with low Apollo coverage. For these,
Hunter's domain-based email pattern inference is the better fallback.

**Requires:** `website` on the lead (to extract domain). Can also fill in
`first`, `last`, `job_position`, `linkedin` when they were empty from Pass 2.

## ICP Title List (v2)

v2 searches Apollo with a broad list spanning all HR/People naming conventions,
including Spanish-language titles common in target companies:

| Cluster | Example titles |
|---------|----------------|
| People / Culture | Head of People, Chief People Officer, CPO, People Director |
| HR / Human Resources | HR Director, Human Resources Director, HR Manager |
| Talent / L&D / Spanish | Talent Director, Director de Recursos Humanos, Responsable de Personas |
| Operations fallback | COO, Chief Operating Officer, Director de Operaciones |
| Leadership fallback | CEO, Founder, Director General |

## GDPR and Spain

Spain is EU territory. Apollo's `reveal_personal_emails=true` flag is blocked for
GDPR contacts — but this is irrelevant. We want **work emails** (`name@company.com`),
not personal webmail. Work emails from the company domain are returned by Apollo's
professional database without that flag. Hunter infers work emails from the domain
pattern, which is also clean for GDPR purposes.

## Credit Cost

| Step | Cost |
|------|------|
| v1: Apollo `/people/match` | 1 credit per matched contact |
| v1: Hunter `/email-finder` | 1 credit per request |
| v2: Apollo `/mixed_people/search` | 0 credits (free search) |
| v2: Apollo `/people/bulk_match` | 1 credit per enriched contact |
| v2: Hunter fallback | 1 credit per request |

Both versions only run on `final_leads` and only when an API key is configured.
A run with 10 qualified leads costs at most 10 Apollo credits + up to 10 Hunter credits
(if Apollo misses everything, which would be unusual).

## What Happens Without API Keys

Both `APOLLO_API_KEY` and `HUNTER_API_KEY` default to empty string.
If neither is set, the entire Pass 3 is silently skipped.
`lead.email` stays `null`. The pipeline output is identical to the pre-Pass-3 behaviour.

## Shared Utilities

Both v1 and v2 share two helper functions that live in a single module to avoid
duplication (see [ADR-015](../adr/ADR-015-pipeline-efficiency-pass.md)):

- **`extract_domain(website)`** — strips a URL to a bare domain (`citibox.com`)
  for Apollo/Hunter lookups. Handles `None`, `www.` prefix, and malformed URLs.
- **`try_hunter(lead, client)`** — Hunter.io fallback; requires both a domain
  and a named contact (`lead.first` + `lead.last`).

Neither enricher defines these functions privately. Both import from the shared module.

## Source Files

- `src/agents/email_enricher.py` — v1 implementation
- `src/agents/email_enricher_v2.py` — v2 implementation
- `src/agents/email_utils.py` — shared `extract_domain` + `try_hunter` utilities
- `src/config.py` — `apollo_api_key`, `hunter_api_key`, `apollo_enricher_version`
- `src/pipeline/runner.py` — dispatch logic (`_enrich_v1` vs `_enrich_v2`)

## Related

- Architecture decision: `adr/ADR-012-email-enrichment.md`
- Efficiency pass: `adr/ADR-015-pipeline-efficiency-pass.md`
- Env vars: `reference/env-vars.md`
- Contact discovery (Pass 2): `explanation/contact-discovery.md`
- Pipeline overview: `explanation/pipeline-overview.md`
