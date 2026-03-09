# ADR-012: Email Enrichment via Apollo + Hunter (Pass 3)

## Status

Accepted

## Context

The pipeline was designed from the start with `email = null` on every lead — the field
exists in the schema but was intentionally left for manual enrichment later.

In practice this created friction: every lead required a separate manual lookup before
any outreach could happen, and the lookup was time-consuming enough that high-quality
leads went cold.

Two B2B contact databases were evaluated for automation:

**Apollo.io** (`/people/match` and `/mixed_people/search` + `/people/bulk_match`):
- 275M+ professional contacts, strong US/global coverage
- Can match by name + domain or by LinkedIn URL
- "Search-first" flow lets Apollo find the right person at a domain by role, not just match
  a name we already have
- 1 credit per enriched contact; search step is free

**Hunter.io** (`/email-finder`):
- Purpose-built for `name + domain → email`
- Uses email pattern inference (first.last@, flast@...) + SMTP delivery verification
- Better EU/Spanish coverage for work email guessing than Apollo
- 1 credit per request; 25 free/month on the free tier

**GDPR and Spain:** Spain is EU territory. Apollo's `reveal_personal_emails=true` is
blocked for GDPR contacts. This is not a problem: we want **work emails** (`name@company.com`)
for B2B outreach — these are returned from Apollo's professional database without that flag.
Hunter infers work emails from the domain pattern, which is also GDPR-safe.

## Decision

Add a **Pass 3 email enrichment step** after the hiring-signal check, operating only on
`final_leads` (score-filtered). Two implementations exist — switchable via `.env`:

### v1 — Match by Name (`email_enricher.py`)

Uses the contact name found by Pass 2 to call Apollo `/people/match` directly, then falls
back to Hunter if Apollo misses.

```
lead.first + lead.last + domain  →  Apollo /people/match  →  email
                                                         ↘  Hunter /email-finder  →  email
```

Best when Pass 2 found a high-quality named contact with a LinkedIn URL (LinkedIn is
Apollo's highest-confidence match signal).

### v2 — Search-First (`email_enricher_v2.py`)

Searches Apollo for the best-titled person at the company domain first (free), then
enriches by Apollo ID (1 credit). Doesn't rely on Pass 2's name at all.

```
domain  →  Apollo /mixed_people/search (ICP roles, free)
        →  pick best match (c_suite/director, has email)
        →  Apollo /people/bulk_match (by ID, 1 credit)  →  email + name + linkedin
                                                     ↘  Hunter fallback  →  email
```

Best when Pass 2 found a lower-tier contact (COO, CEO) but Apollo has a CPO or HR Director
on file. v2 can also bootstrap leads where Pass 2 found no contact at all (it only needs
a domain, not a name).

### Toggle

```bash
APOLLO_ENRICHER_VERSION=v1   # default — fast, name-based
APOLLO_ENRICHER_VERSION=v2   # smarter — role-based, higher champion quality
```

## Consequences

**Positive:**
- Expected email fill rate: 10–25% for v1 (name match), higher for v2 (role search)
- v2 finds the *right* champion (CPO > HR Manager) rather than whoever Tavily surfaced
- Both versions are fully optional — no API keys configured = no-op, zero breaking change
- Credit spend is bounded: only `final_leads` (score ≥ threshold) are enriched

**Negative:**
- Apollo Spanish/EU coverage is weaker than US; hit rate varies by company
- v2 makes 3–4 API calls per company (3 free search + 1 credit match) vs v1's 1 call
- Phone numbers remain empty — Apollo's phone reveal requires async webhook delivery,
  which is not viable for a synchronous CLI pipeline

## Related

- Pass 2 contact discovery: `explanation/contact-discovery.md`
- Env vars reference: `reference/env-vars.md`
- Implementation: `src/agents/email_enricher.py`, `src/agents/email_enricher_v2.py`
