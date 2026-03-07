# ADR-006: 3-Tier Contact Fallback

**Status:** Accepted
**Date:** 2026-03-07

## Context

Pass 2 initially searched only for ICP target roles (HR Director, Head of People).
When no match was found, the lead shipped with empty `first`/`last`/`linkedin`.

Two reasons a match might not be found:
1. The company genuinely has no dedicated HR person (common at 50-100 employees)
2. Tavily didn't index their LinkedIn profile

For case (1), a fallback contact exists and is valuable. At 50-200 employees, the
real buying chain is: HR/People → COO/Operations → CEO/Founder. These people all
have authority to buy a skills assessment product, just with different angles.

## Decision

Implement a 3-tier sequential fallback with early exit:

| Tier | Label | Roles | Rationale |
|---|---|---|---|
| 1 | `hr` | ICP `target_roles` | Champion — feels the pain, drives adoption |
| 2 | `operations` | COO, VP Operations, COO | Often owns HR function at this company size |
| 3 | `leadership` | CEO, Founder, MD | Final decision maker, involved in tooling |

Each tier is one `search_one()` + one `call_llm_json()` call. Stop as soon as a
match is found. Store the tier label in `Lead.contact_tier`.

## Why One Query Per Tier (Not a Combined Query)

Option A (combined): `site:linkedin.com/in/ ("HR Director" OR "COO" OR "CEO") "Acme"`
- One Tavily call
- Problem: CEOs have higher LinkedIn activity → dominate top 3 snippets → we find
  CEOs reliably even when an HR Director exists

Option B (sequential, chosen): try HR first, only escalate if no match
- Worst case: 3 Tavily calls per company
- Higher accuracy: CEO appears only when no HR or COO was found
- Typical average: ~1.5 calls (most companies match Tier 1 or 2)

Accuracy wins over cost here — a Tier 1 contact that sends the right message is
worth much more than a Tier 3 contact discovered more cheaply.

## Why Store `contact_tier` in the CSV

The tier changes the outreach message for the same product:
- **hr**: skills frameworks, L&D impact, employee development
- **operations**: operational efficiency, org-level performance metrics
- **leadership**: scaling people ops, competitive advantage via talent

Without the tier, the sales team either sends one generic message (lower conversion)
or manually re-researches each contact (defeats the tool's purpose).

## Consequences

**Positive:**
- Contact rate significantly higher for companies without dedicated HR
- `contact_tier` enables personalized outreach without manual research
- Adding a Tier 4 is a 2-line change in `contact_finder.py`

**Negative:**
- Up to 3x Tavily calls per company in the worst case
- Three LLM calls in worst case (one per tier)
- Longer Pass 2 time for companies that exhaust all tiers

## Related

- `src/agents/contact_finder.py` — `_OPERATIONS_ROLES`, `_LEADERSHIP_ROLES` constants
- `src/schemas/lead.py` — `contact_tier` field
- `explanation/contact-discovery.md`
- ADR-005: two-pass architecture context
