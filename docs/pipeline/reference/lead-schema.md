# Lead Schema Reference

Every lead in the output CSV maps to one `Lead` Pydantic model instance.

## Fields

| Field | Type | Required | Description |
|---|---|---|---|
| `business` | str | ✅ | Company name |
| `first` | str \| None | — | Decision maker first name |
| `last` | str \| None | — | Decision maker last name |
| `email` | str \| None | — | Champion email (manual enrichment later) |
| `linkedin` | str \| None | — | Contact LinkedIn profile URL |
| `website` | str \| None | — | Company website URL |
| `phone` | str \| None | — | Contact phone (manual enrichment later) |
| `date` | str | ✅ | ISO 8601 date the lead was discovered (auto-filled) |
| `place_of_work` | str \| None | — | Company name + city/country |
| `icp_fit_score` | int (0–10) | ✅ | ICP fit score assigned by icp_scorer |
| `icp_fit_reason` | str | ✅ | One-sentence LLM explanation for the score |
| `source_url` | str | ✅ | URL the lead was extracted from |

## CSV Column Order

The CSV is written in this exact order (matching the user spec):

```
business, first, last, email, linkedin, website, phone,
date, place_of_work, icp_fit_score, icp_fit_reason, source_url
```

## Nullable Fields

`email` and `phone` are intentionally `None` in MVP. The schema supports them
to allow manual enrichment (Apollo, Hunter.io) in a later phase without a
breaking schema change.

## Validation

Leads are validated through Pydantic on creation. A lead without a `business`
name is rejected by `lead_extractor` before it reaches the scorer.
`icp_fit_score` is clamped to 0–10 by the scorer.

## Source File

`src/schemas/lead.py`

## Related
- Output format decision: `adr/ADR-003-csv-output.md`
- Lead extractor: `src/agents/lead_extractor.py`
