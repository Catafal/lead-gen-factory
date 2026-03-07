# LLM Extraction

## What Extraction Does

For each crawled page, `lead_extractor` sends the markdown content to the LLM
with the ICP context and asks it to extract a single structured lead. The LLM
returns JSON or `{"found": false}` if no usable lead is on the page.

## The Single LLM Boundary

All LLM calls go through `src/llm.py` — one async function:

```python
async def call_llm(prompt, system, json_mode=False, model=None) -> str
async def call_llm_json(prompt, system, model=None) -> dict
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

## JSON Mode

Extraction uses `json_mode=True` (`response_format={"type": "json_object"}`).
This instructs the model to return syntactically valid JSON — it doesn't guarantee
schema correctness, which is why the result is validated through `Lead(**data)`.

## LLM Call Count Per Run

```
Stage 1 (ICP parse):        1 call
Stage 2 (query gen):        1 call
Stage 4 (snippet filter):   1 call  ← batch design saves ~80 calls
Stage 6 (extraction):      ~24 calls (one per crawled page)
Stage 7 (scoring):         ~17 calls (one per extracted lead)
─────────────────────────────────────
Total per run:             ~44 calls
```

## Related
- LLM client code: `src/llm.py`
- ICP scorer: `explanation/icp-scoring.md`
- Decision record: `adr/ADR-001-openrouter.md`
- How to change model: `how-to/change-llm-model.md`
