# agents/snippet_filter.py — Pre-filters search result snippets before crawling.
#
# This is the biggest cost-saver in the pipeline. Tavily returns ~100 results,
# but crawling all of them wastes time and quota. We send ALL snippets to the LLM
# in ONE batch call, and it returns only the indices worth crawling (~30%).
#
# Design: batch-in-one-call (not per-snippet) to minimize LLM API usage.

import logging

from src.llm import call_llm_json
from src.schemas.icp import ICPInput

logger = logging.getLogger(__name__)

# Structured output schema — an array of integer indices referencing the input list.
_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "relevant_indices": {"type": "array", "items": {"type": "integer"}},
    },
    "required": ["relevant_indices"],
    "additionalProperties": False,
}

_SYSTEM = "You are a B2B lead research assistant. Filter web search results for relevance."

_PROMPT_TEMPLATE = """
You are filtering web search results to find pages likely to contain B2B leads
matching this ICP:

Roles: {roles}
Company size: {size_min}–{size_max} employees
Industries: {industries}
Geographies: {geographies}
Exclude: {excludes}

Below are search result snippets (index: title + snippet):

{snippets_block}

Return a JSON object with the indices of results worth crawling for leads:
{{"relevant_indices": [0, 3, 7, ...]}}

Include an index if the snippet suggests:
- A company profile matching the ICP
- A person with a matching role at a matching company
- A news article about a company with a matching buying signal
- A directory listing of matching companies

Exclude if:
- Irrelevant industry or geography
- Recruiting/staffing agency
- Generic article with no specific company info
- Too small or too large based on headcount clues

Return ONLY the JSON object.
"""


async def filter_snippets(
    results: list[dict],
    icp: ICPInput,
) -> list[str]:
    """
    Filter search results by snippet relevance using a single batch LLM call.

    Args:
        results: List of dicts with keys: url, title, snippet (from Tavily).
        icp:     Parsed ICP for context.

    Returns:
        List of URLs that passed the filter — ready to crawl.
    """
    if not results:
        return []

    logger.info("Filtering %d search snippets...", len(results))

    # Build numbered list for the LLM — efficient and easy to parse
    snippets_block = "\n".join(
        f"[{i}] {r.get('title', 'No title')}\n    {r.get('snippet', '')}"
        for i, r in enumerate(results)
    )

    prompt = _PROMPT_TEMPLATE.format(
        roles=", ".join(icp.target_roles),
        size_min=icp.company_size_min,
        size_max=icp.company_size_max,
        industries=", ".join(icp.industries),
        geographies=", ".join(icp.geographies),
        excludes=", ".join(icp.exclude_keywords),
        snippets_block=snippets_block,
    )

    data = await call_llm_json(prompt=prompt, system=_SYSTEM, schema=_RESPONSE_SCHEMA)
    relevant_indices = data.get("relevant_indices", [])

    # Map indices back to URLs, guarding against out-of-range
    filtered_urls = [
        results[i]["url"]
        for i in relevant_indices
        if isinstance(i, int) and 0 <= i < len(results)
    ]

    logger.info("Snippet filter: %d → %d relevant URLs", len(results), len(filtered_urls))
    return filtered_urls
