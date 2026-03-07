# llm.py — Single LLM call boundary for the entire pipeline.
#
# Every agent calls `call_llm()` from here. This is the only place
# in the codebase that knows about HTTP / the OpenAI SDK.
#
# To mock the LLM in tests: patch `src.llm.call_llm`.
# To swap providers: change this file only.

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
    json_mode: bool = False,
    model: str | None = None,
) -> str:
    """
    Call the LLM and return the response as a string.

    Args:
        prompt:    User message to send.
        system:    System prompt (role definition).
        json_mode: If True, instructs the model to respond with valid JSON only.
                   Use this when agents need structured extraction.
        model:     Override the default model. Falls back to settings.default_llm_model.

    Returns:
        The model's response content as a plain string.
        If json_mode=True, the string will be valid JSON (parse it with json.loads).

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

    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    logger.debug("LLM call | model=%s | json=%s | prompt_len=%d", chosen_model, json_mode, len(prompt))

    try:
        response = await _client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content or ""
        logger.debug("LLM response | len=%d", len(content))
        return content
    except Exception as exc:
        logger.error("LLM call failed: %s", exc)
        raise RuntimeError(f"LLM call failed: {exc}") from exc


async def call_llm_json(prompt: str, system: str = "You are a helpful assistant.", model: str | None = None) -> dict:
    """
    Convenience wrapper: calls LLM in JSON mode and returns parsed dict.

    Raises:
        RuntimeError: If the response is not valid JSON.
    """
    raw = await call_llm(prompt=prompt, system=system, json_mode=True, model=model)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("LLM returned invalid JSON: %s", raw[:200])
        raise RuntimeError(f"LLM returned invalid JSON: {exc}") from exc
