# LLM Extraction

## What Extraction Does

For each crawled page, `lead_extractor` sends the markdown content to the LLM
with the ICP context and asks it to extract a single structured lead. The LLM
returns JSON or `{"found": false}` if no usable lead is on the page.

## The Single LLM Boundary

All LLM calls go through `src/llm.py` — one async function:

```python
async def call_llm(prompt, system, response_format=None, model=None) -> str
async def call_llm_json(prompt, system, schema=None, model=None) -> dict
```

This boundary has two benefits:
1. **Testability** — mock `src.llm.call_llm_json` and all agents test without API keys.
2. **Replaceability** — swapping providers (OpenRouter → Anthropic direct) means
   changing one file.

## Provider: OpenRouter

All LLM calls route through OpenRouter, which provides a unified API for multiple
model providers. Default model: `google/gemini-2.0-flash-001` (fast, cheap, good
at structured JSON extraction).

```
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
DEFAULT_LLM_MODEL=google/gemini-2.0-flash-001
FALLBACK_LLM_MODEL=anthropic/claude-3-5-haiku
```

## Content Truncation

Pages are truncated to 8,000 characters before being sent to the LLM. Most
company/LinkedIn pages contain the relevant information in the first ~3,000 chars.
This avoids token limit errors and keeps costs predictable.

## Structured Outputs (json_schema Mode)

All JSON calls use `json_schema` structured outputs, not `json_object`. The difference
matters: `json_object` allows the model to return an array or scalar (which crashes
`.get()` calls); `json_schema` with `"type": "object"` guarantees a dict at the root.

Each agent defines a `_RESPONSE_SCHEMA` constant and passes it to `call_llm_json`:

```python
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "score":  {"type": "integer"},
        "reason": {"type": "string"},
    },
    "required": ["score", "reason"],   # fixed-shape agents always include this
}
data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)
```

Agents with conditional response shapes (extractors) omit `"required"` to allow
the `{"found": false}` short-circuit without requiring empty strings for unused fields.

See the full decision record: `adr/ADR-008-structured-outputs.md`.

## LLM Call Count Per Run

```
ICP parse:             1 call
Query generation:      1 call
Snippet filter:        1 call   ← batch design saves ~80 calls
Pass 1 extraction:    ~24 calls (one per crawled page)
Pass 2 contact find:  ~3 calls per company × N companies (3-tier × Tavily snippets)
ICP scoring:          ~17 calls (one per extracted lead)
─────────────────────────────────────────────────────────
Total per run:        ~50–70 calls depending on companies found
```

## Related
- LLM client code: `src/llm.py`
- ICP scorer: `explanation/icp-scoring.md`
- Provider decision: `adr/ADR-001-openrouter.md`
- Structured outputs decision: `adr/ADR-008-structured-outputs.md`
- How to change model: `how-to/change-llm-model.md`
