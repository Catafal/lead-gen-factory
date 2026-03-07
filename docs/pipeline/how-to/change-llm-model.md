# How To: Change the LLM Model

**Goal:** Switch to a different model for extraction, scoring, or all stages.

## Change the default model (all stages)

Edit `.env`:

```
DEFAULT_LLM_MODEL=anthropic/claude-3-5-sonnet
```

Any model available on OpenRouter works. See https://openrouter.ai/models for
the full list.

## Change the model for a specific stage only

Each agent calls `call_llm_json(prompt, system, model=None)`. Pass `model=` to
override for that agent only:

```python
# In src/agents/lead_extractor.py, use a more capable model for extraction:
data = await call_llm_json(
    prompt=prompt,
    system=_SYSTEM,
    model="anthropic/claude-3-5-sonnet",  # override just this stage
)
```

## Recommended models by use case

| Stage | Recommended | Why |
|---|---|---|
| ICP parse, query gen | `google/gemini-2.0-flash-001` | Fast, cheap, sufficient |
| Snippet filter | `google/gemini-2.0-flash-001` | Batch call, low complexity |
| Lead extraction | `anthropic/claude-3-5-sonnet` | Better at structured JSON from messy HTML |
| ICP scoring | `google/gemini-2.0-flash-001` | Simple classification task |

## Related
- LLM client: `src/llm.py`
- Env vars reference: `reference/env-vars.md`
- OpenRouter decision: `adr/ADR-001-openrouter.md`
