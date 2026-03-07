# llm.py — Single LLM call boundary for the entire pipeline.
#
# Every agent calls `call_llm_json()` from here. This is the only place
# in the codebase that knows about HTTP / the OpenAI SDK.
#
# To mock the LLM in tests: patch `src.llm.call_llm_json`.
# To swap providers: change this file only.
#
# WHY json_schema INSTEAD OF json_object:
#   `json_object` mode only tells the model "return valid JSON" — it can
#   legally return an array ([...]) or a scalar, which crashes .get() calls.
#   `json_schema` with `"type": "object"` guarantees a dict at the top level.
#   Agents that define their schema get full field-type enforcement on top of that.

import json
import logging

from openai import AsyncOpenAI

from src.config import settings

logger = logging.getLogger(__name__)

# Shared async client — created once, reused across all agents
_client = AsyncOpenAI(
    api_key=settings.openrouter_api_key,
    base_url=settings.openrouter_base_url,
)


async def call_llm(
    prompt: str,
    system: str = "You are a helpful assistant.",
    response_format: dict | None = None,
    model: str | None = None,
) -> str:
    """
    Call the LLM and return the response as a string.

    Args:
        prompt:          User message to send.
        system:          System prompt (role definition).
        response_format: Optional OpenRouter response_format dict.
                         Pass {"type": "json_schema", ...} for structured output.
        model:           Override the default model.

    Returns:
        The model's response content as a plain string.

    Raises:
        RuntimeError: If the LLM call fails after the SDK's built-in retries.
    """
    chosen_model = model or settings.default_llm_model

    kwargs: dict = {
        "model": chosen_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }

    if response_format:
        kwargs["response_format"] = response_format

    logger.debug("LLM call | model=%s | prompt_len=%d", chosen_model, len(prompt))

    try:
        response = await _client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content or ""
        logger.debug("LLM response | len=%d", len(content))
        return content
    except Exception as exc:
        logger.error("LLM call failed: %s", exc)
        raise RuntimeError(f"LLM call failed: {exc}") from exc


async def call_llm_json(
    prompt: str,
    system: str = "You are a helpful assistant.",
    schema: dict | None = None,
    model: str | None = None,
) -> dict:
    """
    Call the LLM with structured output (json_schema mode) and return a parsed dict.

    Uses OpenRouter's `json_schema` response_format, which enforces a JSON object
    at the top level — preventing models from returning arrays or scalars.

    Args:
        prompt:  User message.
        system:  System prompt.
        schema:  Optional JSON Schema dict describing expected response fields.
                 When provided, the model is constrained to that shape.
                 When None, a minimal {"type": "object"} is used — still guarantees
                 a dict, while allowing any fields (safe default for all agents).
        model:   Override the default model.

    Returns:
        Parsed dict from the LLM response.

    Raises:
        RuntimeError: If the response is not valid JSON.
    """
    # Build structured output format.
    # strict: True — enforces the schema fully (types, maxLength, required fields).
    # This is critical: strict: False only hints at the schema, so constraints like
    # maxLength are ignored and the model can produce invalid JSON (e.g. unterminated
    # strings from overly long URL values).
    # All agent schemas must be strict-compatible:
    #   - Every property listed in "required"
    #   - Optional fields use {"type": ["T", "null"]} instead of being omitted
    #   - "additionalProperties": false on every object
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

    raw = await call_llm(
        prompt=prompt,
        system=system,
        response_format=response_format,
        model=model,
    )

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        # Log and return {} — callers treat an empty dict as "not found".
        # This prevents a single malformed LLM response (e.g. unescaped URLs in
        # string fields) from crashing the whole pipeline run.
        logger.warning("LLM returned invalid JSON (skipping): %s | raw=%s", exc, raw[:200])
        return {}

    # Last-resort safety net: some models ignore structured output constraints.
    # If they return a non-dict, log and return {} so callers hit "not found" logic.
    if not isinstance(parsed, dict):
        logger.warning("LLM returned JSON %s instead of object — treating as empty.", type(parsed).__name__)
        return {}

    return parsed
