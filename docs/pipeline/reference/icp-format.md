# ICP File Format Reference

An ICP file is a plain Markdown file with specific section headings.
The LLM reads it and extracts structured fields — no rigid syntax required.

## Required Sections

The ICP file must contain all six sections below. The LLM will look for them
by heading name (case-insensitive, `##` or `###` level).

```markdown
# ICP: [Name]

## Target Roles
[Comma-separated or bulleted list of job titles]

## Company Size
[Natural language range, e.g. "50 to 500 employees"]

## Industries
[Comma-separated or bulleted list of verticals/sectors]

## Geography
[Countries, regions, or cities]

## Buying Signals
[Bulleted list of observable behaviors indicating they need Skillia]

## Exclude
[Comma-separated or bulleted list of disqualifiers]
```

## Optional Fields

You can add a `min_fit_score` line anywhere:

```markdown
## Minimum Score
7
```

If omitted, defaults to 6.

## Example: `icp_examples/skillia_spain.md`

```markdown
# ICP: Skillia Spain

## Target Roles
HR Director, Head of People, L&D Manager, Chief People Officer

## Company Size
50 to 500 employees

## Industries
Technology, SaaS, Fintech, Scale-ups, Digital agencies

## Geography
Spain — primarily Barcelona and Madrid

## Buying Signals
- Actively hiring for L&D or People Development roles
- Recently received funding (Series A/B/C)
- Fast headcount growth in the past 12 months
- Job postings mentioning "plan de formación" or "formación interna"

## Exclude
Recruiting agencies, HR outsourcing companies, staffing firms
```

## Passing ICP Inline

For quick one-off runs, skip the file entirely:

```bash
python -m src.main research --icp-text "HR Directors at 50-200 person tech companies in Barcelona"
```

The inline text is parsed with the same LLM call. Missing sections are inferred
where possible (e.g. no "Exclude" → empty list).

## Related
- How to write an ICP: `how-to/write-icp.md`
- ICP parsing explanation: `explanation/icp-parsing.md`
- Decision record: `adr/ADR-002-markdown-icp.md`
