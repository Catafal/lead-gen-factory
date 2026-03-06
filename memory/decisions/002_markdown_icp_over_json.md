# Decision: Markdown ICP Input over JSON Schema

**Date:** 2026-03-06  
**Status:** Accepted  
**Tags:** `decision`, `icp`, `input-format`

## Context

The ICP (Ideal Customer Profile) needs to be provided as input by the user. Two formats were considered:

- Strict JSON schema
- Free-text Markdown file

## Decision

**Use free-text Markdown for ICP input.** The LLM parses it into a structured `ICPInput` Pydantic model at pipeline startup.

## Rationale

1. **User-friendly** — Writing markdown is natural; JSON schemas are error-prone for non-developers.
2. **Flexible** — Users can add context, nuance, and examples that a rigid schema would lose.
3. **LLM-native** — LLMs are excellent at structured extraction from natural language. The parsing step costs one cheap LLM call.
4. **Evolutionable** — Adding new ICP fields doesn't require schema migration, just updating the parser prompt.

## Trade-offs

- **Validation is softer** — If the user omits a required section, the LLM might hallucinate defaults instead of raising a hard error. Mitigation: a `validate-icp` CLI command that checks parsed output before running the full pipeline.
- **Non-deterministic parsing** — Same markdown might produce slightly different parsed fields across runs. Acceptable for this use case.

## Required Sections in ICP Markdown

- Target Roles
- Company Size
- Industries
- Geography
- Buying Signals
- Exclude
