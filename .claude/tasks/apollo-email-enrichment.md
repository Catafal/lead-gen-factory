# Task: Apollo.io Email Enrichment — Pass 3

## Problem Statement
The pipeline currently leaves `email` and `phone` empty in every lead (manual enrichment later).
Apollo.io's People API can auto-fill work emails for named contacts — eliminating manual enrichment
for the most valuable field in outbound sales.

## First-Principles Analysis

### Why skip Apollo Search and go straight to Enrichment?
- Pass 2 already gives us: `first`, `last`, `linkedin`, `website`, `business`
- Apollo `/mixed_people/api_search` returns obfuscated last names + no email → useless when we already know the person
- Apollo `/people/match` takes name + domain + linkedin → returns full profile + email
- **Result: 1 credit per lead (not 2), 1 API call (not 2), better accuracy**

### GDPR + Spain
- Spain is EU/GDPR territory
- `reveal_personal_emails=true` excludes GDPR regions → skip this flag entirely
- **Work/professional emails** (from company domain) are returned without it
- We target decision-makers → work email is what matters for B2B outreach

### No Phone
- Phone reveal via Apollo requires async webhook delivery
- Not practical for a synchronous CLI pipeline
- `phone` stays empty (as designed in MVP schema)

## Architecture

### New file: `src/agents/email_enricher.py`
Single-responsibility: Apollo People Match API → fill `lead.email`.

### Modified files:
- `src/config.py` — add `apollo_api_key: str = ""`
- `src/pipeline/runner.py` — call `enrich_emails(final_leads)` after hiring signal
- `requirements.txt` — add `httpx` (async HTTP, no official Apollo SDK)

### Pipeline insertion point
```
Pass 1 (companies)
→ Pass 2 (contacts + scoring)
→ Dedup + score filter         [final_leads]
→ Hiring signal check          [existing]
→ Apollo email enrichment      [NEW — only final_leads with named contact]
→ tracker.add_and_save()
→ output
```

Insert BEFORE `tracker.add_and_save()` and output. Mirrors the hiring_signal pattern exactly.

## Apollo API Details

### Endpoint
`POST https://api.apollo.io/api/v1/people/match`

### Auth
Header: `x-api-key: APOLLO_API_KEY` (must be a **master key**)

### Request params (query string)
```
first_name=Ana
last_name=García
domain=company.com          # extracted from lead.website
linkedin_url=https://...    # if available — Apollo's strongest match signal
```

### Response fields used
```json
{
  "person": {
    "email": "ana.garcia@company.com",
    "email_status": "verified"
  }
}
```

### Credits
- 1 credit per matched person
- 0 credits if person not found (Apollo 200 with empty/null person)
- No extra cost for work email (only `reveal_personal_emails=true` costs extra, which we skip)

### Error handling
| Code | Action |
|------|--------|
| 401  | Log warning, abort enrichment (bad key) |
| 422  | Log warning, skip this lead |
| 429  | Exponential backoff, retry up to 3x |
| any other | Log and skip |

### Rate limiting
Use `asyncio.Semaphore(5)` — parallel but capped at 5 concurrent requests.

## Implementation Tasks

- [ ] **Step 1**: Add `apollo_api_key: str = ""` to `src/config.py`
- [ ] **Step 2**: Create `src/agents/email_enricher.py`
  - `_extract_domain(website_url)` — strips to bare domain (e.g. `company.es`)
  - `_enrich_one(lead, client, sem)` — single-lead Apollo call, mutates `lead.email`
  - `enrich_emails(leads)` — public entry point, skip if no API key, parallel with semaphore
- [ ] **Step 3**: Wire into `src/pipeline/runner.py` after hiring signal
- [ ] **Step 4**: Add `httpx` to `requirements.txt`
- [ ] **Step 5**: Add `apollo_enriched` field to `Lead` schema (bool — for CSV transparency)

## Key Constraints
- Must be completely optional (no APOLLO_API_KEY → silently skip)
- Mutates leads in-place (same pattern as hiring_signal)
- Only enriches leads with `first` AND `last` (no point matching with no name)
- Only enriches `final_leads` (score-filtered) — not all raw leads
- Max 200 lines in email_enricher.py
- httpx async (fits the existing asyncio architecture)

## Changes Summary (for handover)
_To be filled as tasks complete._
