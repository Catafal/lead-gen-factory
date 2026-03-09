# Multi-Contact Discovery

An optional extension of Pass 2. For companies that signal a structured People org,
the pipeline finds multiple decision-makers instead of just the single best contact,
emitting one CSV row per person.

## Why Multiple Contacts

B2B outreach research consistently shows multi-threading — sending to 2-3 people at
the same account — roughly doubles response rates compared to single-threaded outreach.
The reason: champions need internal advocates; gatekeepers need peers to validate; and
large orgs have multiple buyers for the same tool.

For a 200-person Spanish scale-up with a Series B, the Tavily snippet pool for Tier 1
often contains:

```
Ana García · Chief People Officer at TravelPerk · linkedin.com/in/anagarcia
Marta López · HR Director at TravelPerk · linkedin.com/in/martalopez
```

The old pipeline kept Ana and discarded Marta. Multi-contact discovery keeps both.

## The Gating Decision — should_multi_thread()

Multi-contact search costs one extra LLM call (the rubric). For small bootstrapped
companies, this cost yields no value — they have one HR generalist, not two.

Before running multi-contact extraction, `should_multi_thread(company, icp)` evaluates
5 dimensions scored 0–10:

| Dimension | What it measures |
|-----------|-----------------|
| `company_size` | 200+ employees → multiple specialised HR roles almost certain |
| `growth_trajectory` | Series B/C funding, active hiring → org structure expanding |
| `org_complexity` | VC-backed tech scale-up → CPO + HR Director pattern common |
| `strategic_value` | Strong ICP signals → worth extra search investment |
| `outreach_uplift` | Probabilistic: does a 2nd thread meaningfully improve odds here? |

Average of all 5 scores compared against `MULTI_THREAD_SCORE_THRESHOLD` (default 6.0):
- `avg >= 6.0` → multi-contact search
- `avg < 6.0` → single contact (existing behaviour)

The LLM receives all company signals from Pass 1 enrichment: `estimated_size`,
`funding_stage`, `growth_signals`, `news_context`. These fields are already
populated before Pass 2 begins. On any LLM error, the decision falls back to
`False` (single contact) — no pipeline breakage.

## The Search — _fetch_hr_snippets() Shared Pool

Both single-contact and multi-contact extraction use the same 3 parallel Tavily
cluster searches (via `_fetch_hr_snippets()`). The only difference is what the
LLM is asked to do with the snippet pool:

| Mode | LLM instruction | Schema |
|------|----------------|--------|
| Single (`_search_hr_broad`) | "find the single best decision-maker" | `{found, first, last, title, linkedin}` |
| Multi (`_search_hr_broad_multi`) | "find ALL decision-makers, max 3, ranked by seniority" | `{contacts: [{first, last, title, linkedin}]}` |

No extra Tavily calls. The only added cost is one LLM call per company for the
multi-contact extraction (and one for the rubric decision).

## Output Format — One Row per Contact

Each contact becomes its own `Lead` row. Company-level fields repeat:

| Field | Same across all rows? |
|-------|----------------------|
| `business`, `website`, `place_of_work` | Yes |
| `icp_fit_score`, `icp_fit_reason` | Yes — score is company-level |
| `source_url`, `date`, `hiring_signal` | Yes |
| `first`, `last`, `linkedin`, `job_position`, `contact_tier` | No — one per contact |
| `email` | No — Pass 3 enriches each contact separately |

In the CSV, a multi-threaded company looks like:

```
TravelPerk, Ana, García,  , https://linkedin.com/in/anagarcia,  ..., 8, hr
TravelPerk, Marta, López, , https://linkedin.com/in/martalopez, ..., 8, hr
```

Outreach tools import this naturally — one row = one sequence.

## Deduplication — Multi-Thread Aware

The deduplicator was updated with `_different_named_contacts()`: two rows for the
same company are only collapsed if they point to the **same person** (similar names)
or if both have blank contacts. Different named contacts for the same company are
preserved as separate rows.

This prevents genuine multi-thread contacts from being collapsed back to one, while
still correctly deduplicating the same person found via two different search paths.

## Cost Profile

| Scenario | Extra cost vs. single contact |
|----------|-------------------------------|
| Rubric decides NO (small company) | +1 LLM call (rubric) |
| Rubric decides YES, 1 contact found | +2 LLM calls (rubric + multi-extract) |
| Rubric decides YES, 2-3 contacts found | +2 LLM calls — same Tavily calls |

The Tavily calls are **shared** — no extra search quota for multi-contact mode.

## Tuning

- **`MULTI_THREAD_SCORE_THRESHOLD=6.0`** (default): balanced — fires for funded
  scale-ups (100+ employees, Series A+), skips small bootstrapped companies.
- **Set to `10`** to effectively disable multi-threading (impossible to score 10).
- **Set to `4`** to enable for most companies with any growth signals.

## Source Files

- `src/agents/contact_finder.py` — `should_multi_thread()`, `find_contacts_multi()`,
  `_fetch_hr_snippets()`, `_search_hr_broad_multi()`
- `src/pipeline/runner.py` — `_pass2_find_contacts()` branching logic
- `src/pipeline/deduplicator.py` — `_different_named_contacts()` guard
- `src/config.py` — `multi_thread_score_threshold`

## Related

- Contact discovery (Pass 2 overview): `explanation/contact-discovery.md`
- Architecture decision: `adr/ADR-013-multi-contact-discovery.md`
- Env vars: `reference/env-vars.md`
- Pipeline overview: `explanation/pipeline-overview.md`
