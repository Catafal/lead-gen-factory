# ADR-001: Use OpenRouter as LLM Provider

## Status
Accepted

## Context
The pipeline needs LLM inference for 5 stages (ICP parsing, query generation,
snippet filtering, lead extraction, ICP scoring). We needed a provider that:
- Supports multiple models under one API key
- Has an OpenAI-compatible API (no new SDK to learn)
- Is already in Skillia's existing stack

## Decision
Use OpenRouter via the `openai` SDK with `base_url=https://openrouter.ai/api/v1`.
Default model: `google/gemini-2.0-flash-001` (fast + cheap for structured extraction).

## Alternatives Considered
- **Anthropic direct**: Good models, but requires Anthropic SDK separately — more surface area.
- **OpenAI direct**: No access to Gemini or other models; less flexibility.
- **Local models via Ollama**: Eliminates API costs but requires GPU infra and degrades output quality for structured extraction.

## Consequences

### Positive
- Single API key for all models
- Can swap default model by changing one env var
- `openai` SDK is already understood by the team

### Negative
- Extra hop through OpenRouter adds minor latency (~50ms)
- Dependent on OpenRouter uptime in addition to underlying model provider

## Related
- LLM explanation: `explanation/llm-extraction.md`
- Env vars: `reference/env-vars.md`
