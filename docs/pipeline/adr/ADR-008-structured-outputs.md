# ADR-008: Structured Outputs via json_schema Mode (strict: True)

## Status
Accepted

## Context

During the first real pipeline run, `company_extractor` crashed with:

```
AttributeError: 'list' object has no attribute 'get'
```

Root cause: `json_object` mode only tells the model "return valid JSON". A JSON
array (`[...]`) is valid JSON — so the model occasionally returned an array, and
every agent's `.get("found")` call failed on a list.

A secondary bug appeared: `ICP parsing failed — 6 validation errors`. The model
omitted fields it judged optional, returning only partial objects.

A third issue: unterminated JSON when the `website` field contained a long URL with
anchors/tracking params that exceeded the token budget — the JSON was cut off mid-string.

## Decision

Switch all LLM JSON calls from `json_object` to `json_schema` mode with `strict: True`.

```python
response_format = {
    "type": "json_schema",
    "json_schema": {
        "name": "result",
        "strict": True,
        "schema": schema if schema is not None else {
            "type": "object",
            "additionalProperties": False,
        },
    },
}
```

`strict: True` fully enforces the schema — the model **cannot** omit required fields,
exceed `maxLength`, or return wrong types. This is the only mode that actually
constrains model output (see OpenRouter docs: strict:False is only a hint).

### Nullable fields pattern for the `found: false` case

With `strict: True`, every field in `properties` **must** appear in `required`. But
agents like `company_extractor` legitimately return `{"found": false}` with no other
data. The solution: keep all fields in `required` but mark optional ones as nullable:

```python
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "found":    {"type": "boolean"},
        "business": {"type": ["string", "null"]},   # null when found: false
        "website":  {"type": ["string", "null"], "maxLength": 80},
    },
    "required": ["found", "business", "website"],   # all required, but nullable
    "additionalProperties": False,                  # required for strict: True
}
```

The model returns `null` for unused fields instead of omitting them — strict: True
compatible, and callers do the `if data.get("business")` null check as before.

`maxLength: 80` on `website` prevents runaway URLs that break JSON encoding.

## Schema Patterns

### All agents — strict: True + nullable fields
```python
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "found":    {"type": "boolean"},
        "first":    {"type": ["string", "null"]},
        "last":     {"type": ["string", "null"]},
        "linkedin": {"type": ["string", "null"]},
    },
    "required": ["found", "first", "last", "linkedin"],
    "additionalProperties": False,
}
```

### Fixed-shape agents (no optional fields needed)
```python
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "queries": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["queries"],
    "additionalProperties": False,
}
```

## Affected Files

| File | Change |
|---|---|
| `src/llm.py` | `strict: True`, `additionalProperties: False` in default schema |
| `src/agents/icp_parser.py` | All fields in `required`, `additionalProperties: False` |
| `src/agents/query_generator.py` | `additionalProperties: False` |
| `src/agents/snippet_filter.py` | `additionalProperties: False` |
| `src/agents/icp_scorer.py` | `additionalProperties: False` |
| `src/agents/company_extractor.py` | Nullable fields, `maxLength: 80` on website |
| `src/agents/lead_extractor.py` | All fields nullable, all in `required` |
| `src/agents/contact_finder.py` | All fields nullable, all in `required` |

## Alternatives Considered

- **Keep `json_object` + isinstance check**: Added as last-resort in `call_llm_json`,
  but not a substitute — arrays still reach agent code in edge cases.
- **`strict: False` with `required`**: Partially fixes field omission but does NOT
  enforce `maxLength`, types, or other constraints. Only a hint to the model.
  Rejected — false sense of safety. Strict:True is the only real enforcement.
- **Pydantic validation after parsing**: Already done for `Lead` and `ICPInput`.
  Does not prevent array crash upstream.

## Consequences

### Positive
- `strict: True` fully constrains model output — type errors, missing fields,
  and oversized strings are all prevented at the schema level
- `maxLength: 80` on `website` prevents JSON truncation from long URLs
- Each agent explicitly declares its expected response shape — self-documenting
- `isinstance(parsed, dict)` safety net in `call_llm_json` remains as last resort
- 40 tests pass — mocking `call_llm_json` is unaffected

### Negative
- Each agent carries a `_RESPONSE_SCHEMA` constant (~10–15 lines)
- `additionalProperties: False` is required on every schema — easy to miss when
  adding new schemas

## Related
- LLM client: `src/llm.py`
- LLM explanation: `explanation/llm-extraction.md`
- OpenRouter decision: `adr/ADR-001-openrouter.md`
