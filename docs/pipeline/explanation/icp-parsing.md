# ICP Parsing

## What It Is

The ICP (Ideal Customer Profile) is provided as **free-text** — either a markdown
file or an inline string. On startup, `icp_parser` sends that text to the LLM and
extracts a structured `ICPInput` model. This runs once; every downstream stage
receives `ICPInput`, never the raw string alone.

## Why Free-Text Instead of JSON Schema

A rigid JSON schema requires the user to know and maintain field names and types.
A markdown ICP file can be written in plain English, updated by anyone, and
versioned alongside code without touching any Python.

The LLM handles the translation from human intent to machine structure.

## The ICPInput Model

```python
class ICPInput(BaseModel):
    raw_text: str            # kept — agents inject it into prompts for full nuance
    target_roles: list[str]
    company_size_min: int
    company_size_max: int
    industries: list[str]
    geographies: list[str]
    buying_signals: list[str]   # observable behaviors indicating need for Skillia
    exclude_keywords: list[str]
    min_fit_score: int = 6      # leads below this are dropped from output
```

`raw_text` is stored alongside the parsed fields. Downstream agents inject it into
prompts so the LLM retains the original nuance — things like tone or context that
don't survive JSON extraction cleanly.

## Required Sections in an ICP File

An ICP file must contain these sections (order doesn't matter):

| Section | What to write |
|---|---|
| Target Roles | Job titles of decision makers |
| Company Size | Employee range ("50 to 500 employees") |
| Industries | Verticals/sectors |
| Geography | Countries, regions, or cities |
| Buying Signals | Observable behaviors indicating the company needs Skillia |
| Exclude | Company types or keywords that disqualify a lead |

## Related
- ICP format reference: `reference/icp-format.md`
- How to write an ICP: `how-to/write-icp.md`
- Decision record: `adr/ADR-002-markdown-icp.md`
