# Lead Schema Reference

Every lead in the output CSV maps to one `Lead` Pydantic model instance.

## Fields

| Field            | Type        | Required | Description                                         |
| ---------------- | ----------- | -------- | --------------------------------------------------- |
| `business`       | str         | ✅       | Company name                                        |
| `first`          | str \| None | —        | Decision maker first name                           |
| `last`           | str \| None | —        | Decision maker last name                            |
| `email`          | str \| None | —        | Champion email (manual enrichment later)            |
| `linkedin`       | str \| None | —        | Contact LinkedIn profile URL                        |
| `job_position`   | str \| None | —        | Contact's job title (e.g. HR Director, CEO, COO)    |
| `website`        | str \| None | —        | Company website URL                                 |
| `phone`          | str \| None | —        | Contact phone (manual enrichment later)             |
| `date`           | str         | ✅       | ISO 8601 date the lead was discovered (auto-filled) |
| `place_of_work`  | str \| None | —        | Company name + city/country                         |
| `icp_fit_score`  | int (0–10)  | ✅       | ICP fit score assigned by icp_scorer                |
| `icp_fit_reason` | str         | ✅       | One-sentence LLM explanation for the score          |
| `source_url`     | str         | ✅       | URL the lead was extracted from                     |
| `contact_tier`   | str \| None | —        | Which fallback tier found this contact (see below)  |

## `contact_tier` Values

Tells outreach which angle to use. Set by `contact_finder` in Pass 2.

| Value          | Meaning                                                | Outreach angle                                        |
| -------------- | ------------------------------------------------------ | ----------------------------------------------------- |
| `"hr"`         | ICP target role found (HR Director, Head of People...) | Skills frameworks, L&D programs, employee development |
| `"operations"` | COO / VP Operations fallback                           | Operational efficiency, org performance               |
| `"leadership"` | CEO / Founder fallback                                 | Scaling people ops, retention, competitive advantage  |
| `null`         | No contact found at any tier                           | Manual enrichment needed                              |

## CSV Column Order

The CSV is written in this exact order:

```
business, first, last, email, linkedin, job_position, website, phone,
date, place_of_work, icp_fit_score, icp_fit_reason, source_url, contact_tier
```

## Nullable Fields

`email` and `phone` are intentionally `None` in MVP. The schema supports them
to allow manual enrichment (Apollo, Hunter.io) in a later phase without a
breaking schema change.

`first`, `last`, `linkedin`, `job_position` are `None` when `contact_finder` found no
match across all three tiers. The company data is still valid.

`job_position` captures the exact job title string returned by the contact search
(e.g. `"HR Director"`, `"COO"`, `"Founder"`). It is written to the CSV and to the
Google Sheet `Job Position` column.

## Validation

Leads are validated through Pydantic on creation. A lead without a `business`
name is rejected before it reaches the scorer. `icp_fit_score` is clamped to
0–10 by the scorer.

## Source File

`src/schemas/lead.py`

## Related

- Output format decision: `adr/ADR-003-csv-output.md`
- Contact discovery: `explanation/contact-discovery.md`
- Contact tier fallback decision: `adr/ADR-006-contact-tier-fallback.md`
- Google Sheets column mapping: `adr/ADR-010-google-sheets-crm.md` (Columns Written section)
