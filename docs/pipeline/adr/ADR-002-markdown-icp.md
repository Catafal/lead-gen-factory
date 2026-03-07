# ADR-002: ICP Input as Free-Text Markdown (Not JSON Schema)

## Status
Accepted

## Context
The ICP must be easy to update without touching Python code. Sales and ops
teams need to define and iterate the ICP independently of engineering.

Two options were evaluated: a rigid JSON schema, or a free-text markdown file.

## Decision
The ICP is a free-text markdown file (or inline string) parsed by the LLM into
a structured `ICPInput` Pydantic model at pipeline startup. The raw text is
preserved alongside the parsed fields.

## Alternatives Considered
- **JSON schema**: Precise and machine-readable from the start, but requires
  the user to know field names, types, and JSON syntax. Changes require careful
  editing. Non-engineering users struggle with it.
- **YAML schema**: Same issues as JSON, slightly more human-readable.

## Consequences

### Positive
- ICP files are readable and writable by anyone
- No schema to maintain
- Easy to version in git as plain text
- `raw_text` is passed into prompts so the LLM retains full nuance

### Negative
- LLM parsing adds one extra API call at startup
- Parsing quality depends on LLM — a very poorly formatted ICP may produce
  incomplete structured fields (mitigated by `validate-icp` command)

## Related
- ICP parsing explanation: `explanation/icp-parsing.md`
- ICP format reference: `reference/icp-format.md`
