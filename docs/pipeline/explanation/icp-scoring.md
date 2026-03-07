# ICP Scoring

## What Scoring Does

After extraction, each `Lead` is scored 0–10 against the `ICPInput` by the
`icp_scorer` agent. The score and a one-sentence reason are attached to the lead.
Leads below `min_fit_score` (default: 6) are dropped before writing the CSV.

## Why Scoring Is a Separate Stage

Extraction and scoring are intentionally separate agents with separate
responsibilities (SOLID: Single Responsibility Principle):

- `lead_extractor` answers: "what information is on this page?"
- `icp_scorer` answers: "how well does this lead match our criteria?"

Mixing the two into one prompt produces lower quality on both tasks.

## Scoring Guide (in the prompt)

| Score | Meaning |
|---|---|
| 9–10 | Perfect match on all criteria + buying signals present |
| 7–8 | Strong match, minor gaps (e.g. unknown company size) |
| 5–6 | Partial match — some criteria fit, others unknown |
| 3–4 | Weak match — geography or industry mismatch |
| 0–2 | Clear disqualifier present |

## Failure Handling

If the LLM call fails or returns invalid JSON, `score_lead` returns `(0, "Scoring failed")`
and logs a warning. The lead is not dropped at this point — it receives score 0,
which means it will be filtered out in Stage 9 if `min_fit_score > 0`.

## Related
- Scoring code: `src/agents/icp_scorer.py`
- Lead schema with score fields: `reference/lead-schema.md`
- LLM extraction context: `explanation/llm-extraction.md`
