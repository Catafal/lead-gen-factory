# Decision: OpenRouter over Direct LLM APIs

**Date:** 2026-03-06  
**Status:** Accepted  
**Tags:** `decision`, `llm`, `openrouter`

## Context

We need an LLM provider for multiple pipeline stages (query generation, snippet filtering, lead extraction, ICP scoring). Options considered:

- Direct OpenAI API
- Direct Anthropic API
- OpenRouter (LLM gateway)

## Decision

**Use OpenRouter as the single LLM provider**, accessed via the standard `openai` Python SDK with a custom `base_url`.

## Rationale

1. **Model flexibility** — OpenRouter gives access to 100+ models (OpenAI, Anthropic, Google, Meta) through a single API key and billing account.
2. **Easy model swapping** — Changing models is a config change, not a code change. Default: `google/gemini-2.0-flash-001` (fast, cheap). Fallback: `anthropic/claude-3-5-haiku`.
3. **Already used in Skillia stack** — Consistent with existing infrastructure.
4. **OpenAI SDK compatible** — No custom client code needed, just set `base_url`.
5. **Single billing** — One account to manage instead of multiple provider accounts.

## Trade-offs

- **Latency:** ~50-100ms overhead vs direct API (acceptable for batch pipeline).
- **Dependency:** If OpenRouter goes down, the entire pipeline stops. Mitigation: could add direct-API fallback later if needed.
