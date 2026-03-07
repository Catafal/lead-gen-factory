# ADR-008: Structured Outputs via json_schema Mode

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

A secondary bug appeared after switching models: `ICP parsing failed — 6 validation
errors`. With `strict: False` and no `required` list in the schema, Gemini 2.0 Flash
omitted fields it judged optional, returning only partial objects.

## Decision

Switch all LLM JSON calls from `json_object` to `json_schema` structured outputs.

```python
response_format = {
    "type": "json_schema",
    "json_schema": {
        "name": "result",
        "strict": False,           # allows partial shapes (found: false pattern)
        "schema": schema or {"type": "object"},
    },
}
```

Two complementary rules govern the schemas across agents:

### Rule 1 — `type: object` prevents array responses
`json_schema` with `"type": "object"` at the root guarantees the model returns a
dict, not an array or scalar. This eliminates the `AttributeError` class of bug.

### Rule 2 — `required` forces all fields in fixed-shape agents
Agents that always expect every field (ICP parser, query generator, snippet filter,
scorer) include a `"required"` array in their schema. This prevents models from
silently omitting fields under `strict: False`.

Agents with conditional response shapes (company extractor, lead extractor, contact
finder) do NOT use `required`, because they legitimately return `{"found": false}`
with no other fields present.

## Schema Patterns

### Fixed-shape agents (always need all fields)
```python
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "queries": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["queries"],   # forces field presence even with strict: False
}
data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)
```

### Conditional-shape agents (found: false pattern)
```python
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "found":    {"type": "boolean"},
        "business": {"type": "string"},
        # ... other optional fields
    },
    # NO required — {"found": false} alone is valid
}
```

## Affected Files

| File | Schema type |
|---|---|
| `src/llm.py` | Core change — `json_schema` response_format built here |
| `src/agents/icp_parser.py` | Fixed-shape + `required` |
| `src/agents/query_generator.py` | Fixed-shape + `required` |
| `src/agents/snippet_filter.py` | Fixed-shape + `required` |
| `src/agents/icp_scorer.py` | Fixed-shape + `required` |
| `src/agents/company_extractor.py` | Conditional-shape, no `required` |
| `src/agents/lead_extractor.py` | Conditional-shape, no `required` |
| `src/agents/contact_finder.py` | Conditional-shape, no `required` |

## Alternatives Considered

- **Keep `json_object` + add isinstance check**: Added as last-resort safety net
  in `call_llm_json`, but not a substitute — arrays still reach agent code in edge
  cases before the check fires.
- **`strict: True`**: Would require every property in `required`. Breaks the
  `found: false` pattern, forcing agents to return empty strings for unused fields.
  Rejected — adds noise and complicates prompts.
- **Pydantic validation after parsing**: Already done for `Lead` and `ICPInput`.
  Does not prevent the array crash upstream.

## Consequences

### Positive
- Eliminates the `'list' object has no attribute 'get'` class of crash
- Each agent explicitly declares its expected response shape — self-documenting
- The `isinstance(parsed, dict)` safety net in `call_llm_json` remains as last resort
- 40 tests pass — mocking `call_llm_json` is unaffected by the change

### Negative
- Each agent now carries a `_RESPONSE_SCHEMA` constant (~10 lines)
- `strict: False` means the model is not fully constrained — `required` closes
  the gap for fixed-shape agents but cannot guarantee field values are correct types

## Related
- LLM client: `src/llm.py`
- LLM explanation: `explanation/llm-extraction.md`
- OpenRouter decision: `adr/ADR-001-openrouter.md`
