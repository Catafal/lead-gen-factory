# ADR-013: Multi-Contact Discovery — Multiple Rows per Company

## Status

Accepted

## Context

Pass 2 found the single best champion per company and discarded every other
contact in the Tavily snippet pool. For a 150-person Spanish scale-up, the pool
might contain a Chief People Officer, an HR Director, and a Head of Talent — we
kept one and dropped two.

B2B outreach research shows multi-threading (contacting 2-3 people at the same
company simultaneously) roughly doubles response rates for account-based campaigns.
The industry standard data format for outreach tools (Instantly, Lemlist, Apollo
sequences) is **one row per person**, not one row per company.

Two approaches were evaluated:

**Option A — Additional contacts field**: keep the primary contact, store extras
in a semicolon-separated text column. Simple but unusable by outreach automation.

**Option B — Multiple rows per company**: emit N rows per company when N contacts
are found. Same company columns, different person columns. Industry standard.

**Constraint**: multi-contact search should NOT run for every company. A 60-person
bootstrapped startup almost certainly has one generalist HR person. Running the
extra LLM extraction call for every company wastes credits on companies that will
return only one contact anyway. An LLM rubric gates the decision.

## Decision

Implement **Option B**. For each company in Pass 2:

1. Call `should_multi_thread(company, icp)` — an LLM rubric that scores 5 dimensions
   (0–10 each) and returns True if the average meets `MULTI_THREAD_SCORE_THRESHOLD`
   (default 6.0).
2. If True: call `find_contacts_multi()` — returns up to 3 contacts ranked by
   seniority from the same Tavily snippet pool.
3. If False: call `find_contact()` (existing single-contact path, unchanged).
4. Emit one `Lead` row per contact found. All rows share the same company-level
   fields (score, website, place_of_work). Only person fields differ.

The deduplicator was updated to be multi-thread-aware: two rows for the same
company with **different named contacts** are preserved; genuine duplicates (same
person from two search paths) are still collapsed.

## Rubric Dimensions

| Dimension | First-principles logic |
|-----------|----------------------|
| `company_size` | Larger orgs have specialised HR roles |
| `growth_trajectory` | Fast-growing companies create titles ahead of headcount |
| `org_complexity` | VC-backed tech scale-ups have structured People teams |
| `strategic_value` | High-signal companies justify extra search investment |
| `outreach_uplift` | Probabilistic: does a 2nd thread improve response odds here? |

Average of 5 scores >= threshold → multi-thread. Falls back to single contact on
any LLM failure.

## Consequences

**Positive:**
- CSV has one row per person-to-outreach, compatible with all outreach tools
- Companies with structured People orgs get 2-3 contacts instead of 1
- Fallback to single contact on failure — zero pipeline breakage risk
- Threshold is configurable (`MULTI_THREAD_SCORE_THRESHOLD`) — tune up to disable

**Negative:**
- Multi-thread companies now make 1 extra LLM call (rubric) + same Tavily calls
  (snippet pool is shared via `_fetch_hr_snippets`)
- Same company appears N times in CSV — dedup logic must be contact-aware
- ICP score repeats across rows for the same company (it's company-level, not
  contact-level)

## Related

- Contact discovery explanation: `explanation/contact-discovery.md`
- Multi-contact explanation: `explanation/multi-contact-discovery.md`
- Dedup decision: `adr/ADR-004-fuzzy-dedup.md`
- Env vars: `reference/env-vars.md`
